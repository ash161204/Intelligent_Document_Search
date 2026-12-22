"""Adding, preparing, listing and deleting manuals. People reach their own manuals, and can read the samples."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import numpy as np
import psycopg
from psycopg.types.json import Jsonb

from app import config, db, pdf
from app.errors import AppError, DuplicateManual, InvalidUpload, ManualNotFound, ManualNotReady, PageNotFound, StorageFull, TooManyManuals
from app.search import models
from app.search.chunking import Chunk, build_chunks

logger = logging.getLogger(__name__)

COLUMNS = "id, title, page_count, status, error, created_at, sample"
NO_TEXT = "No readable text was found. This looks like a scanned manual, which isn't supported yet."

# One at a time: preparing a manual keeps the CPU busy, and searches should stay fast meanwhile.
_worker: ThreadPoolExecutor | None = None


def start_worker() -> None:
    global _worker
    _worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prepare-manual")
    _worker.submit(_warm_up)
    sync_samples()
    with db.pool.connection() as conn:  # finish anything a restart interrupted
        for row in conn.execute("SELECT id FROM manuals WHERE status = 'processing' ORDER BY created_at"):
            _worker.submit(prepare, row["id"])


def stop_worker() -> None:
    if _worker is not None:
        _worker.shutdown(wait=True, cancel_futures=True)


def _warm_up() -> None:
    try:
        models.warm_up()
    except Exception:  # noqa: BLE001 - tried again on first use
        logger.exception("search models failed to load")


def _listed_samples() -> list[tuple[dict, Path]]:
    listed = json.loads(config.SAMPLES_FILE.read_text(encoding="utf-8"))
    return [(sample, config.SAMPLES_FILE.parent / sample["file"]) for sample in listed]


def save_sample_passages() -> None:
    """Reads the samples ahead of time. The image build does this, because a 512 MB server runs out of memory doing it at start."""
    for _, path in _listed_samples():
        chunks, vectors = _read(path.read_bytes())
        np.savez(path.with_suffix(".passages.npz"), page=[c.page for c in chunks], heading=[c.heading for c in chunks],
                 text=[c.text for c in chunks], vector=vectors)


def _load_passages(path: Path) -> tuple[list[Chunk], np.ndarray]:
    with np.load(path) as saved:
        chunks = [Chunk(int(p), str(h), str(t)) for p, h, t in zip(saved["page"], saved["heading"], saved["text"])]
        return chunks, saved["vector"]


def sync_samples() -> None:
    """Makes the shared samples in the database match samples.json.

    Uses the passages read ahead of time if there are any; otherwise a new sample is prepared like any other manual.
    """
    with db.pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(7230042)")  # two servers starting together must not race
        keep = []
        for order, (sample, path) in enumerate(_listed_samples()):
            data = path.read_bytes()
            row = conn.execute(
                "INSERT INTO manuals (title, sha256, page_count, sample) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (sha256) WHERE user_id IS NULL DO UPDATE SET title = excluded.title, sample = excluded.sample, "
                "status = CASE manuals.status WHEN 'failed' THEN 'processing' ELSE manuals.status END RETURNING id, status",
                (sample["title"], hashlib.sha256(data).digest(), pdf.inspect(data)[0],
                 Jsonb({"order": order, "credit": sample["credit"], "source": sample["source"], "examples": sample["examples"]})),
            ).fetchone()
            conn.execute("INSERT INTO manual_files (manual_id, pdf) VALUES (%s, %s) ON CONFLICT DO NOTHING", (row["id"], data))
            keep.append(row["id"])
            saved = path.with_suffix(".passages.npz")
            if row["status"] == "processing" and saved.exists():
                _store(conn, row["id"], *_load_passages(saved))
        conn.execute("DELETE FROM manuals WHERE user_id IS NULL AND id <> ALL(%s)", (keep,))


def _title(filename: str, inside: str) -> str:
    stem = re.sub(r"\.pdf$", "", filename.replace("\\", "/").rsplit("/", 1)[-1], flags=re.I)
    from_name = pdf.clean(re.sub(r"[_\-]+", " ", stem))
    looks_real = len(inside.split()) >= 2 and not re.search(r"\.(docx?|indd|pdf|qxd)\b|untitled|microsoft word", inside, re.I)
    return (inside if looks_real else from_name or "Untitled manual")[:200]


def add(conn: psycopg.Connection, user: dict, filename: str, data: bytes) -> dict:
    if not data.lstrip()[:5] == b"%PDF-":
        raise InvalidUpload("Please choose a PDF file.")
    pages, inside_title = pdf.inspect(data)
    if pages == 0:
        raise InvalidUpload("This PDF has no pages.")
    if pages > config.MAX_PAGES:
        raise InvalidUpload(f"This manual has {pages} pages. The limit is {config.MAX_PAGES}.")

    conn.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (user["id"],))  # two uploads at once can't pass the limit
    count = conn.execute("SELECT count(*) AS n FROM manuals WHERE user_id = %s", (user["id"],)).fetchone()["n"]
    limit = config.MAX_MANUALS_PER_USER if user["email"] else config.MAX_MANUALS_PER_GUEST
    if count >= limit:
        raise TooManyManuals(f"You can keep up to {limit} manuals. Delete one to add another"
                             + ("." if user["email"] else ", or create an account."))
    if config.MAX_DATABASE_MB:
        used = conn.execute("SELECT pg_database_size(current_database()) AS bytes").fetchone()["bytes"]
        if used + len(data) > config.MAX_DATABASE_MB * 1024 * 1024:
            raise StorageFull()
    try:
        manual = conn.execute(
            f"INSERT INTO manuals (user_id, title, sha256, page_count) VALUES (%s, %s, %s, %s) RETURNING {COLUMNS}",
            (user["id"], _title(filename, inside_title), hashlib.sha256(data).digest(), pages),
        ).fetchone()
    except psycopg.errors.UniqueViolation as e:
        raise DuplicateManual() from e
    conn.execute("INSERT INTO manual_files (manual_id, pdf) VALUES (%s, %s)", (manual["id"], data))
    conn.commit()  # the worker uses its own connection, so the rows must be visible first
    _worker.submit(prepare, manual["id"])
    return manual


def prepare(manual_id: UUID) -> None:
    """Runs in the background: PDF -> passages -> vectors -> ready to search."""
    try:
        with db.pool.connection() as conn:
            row = conn.execute("SELECT pdf FROM manual_files WHERE manual_id = %s", (manual_id,)).fetchone()
        if row is None:
            return  # deleted while waiting
        chunks, vectors = _read(row["pdf"])
        if not chunks:
            _finish(manual_id, NO_TEXT)
            return
        with db.pool.connection() as conn:
            if conn.execute("SELECT 1 FROM manuals WHERE id = %s FOR UPDATE", (manual_id,)).fetchone() is None:
                return  # deleted while we worked
            _store(conn, manual_id, chunks, vectors)
    except AppError as e:
        _finish(manual_id, e.message)
    except Exception:  # noqa: BLE001 - shown to the user as a failed manual, details in the log
        logger.exception("preparing manual %s failed", manual_id)
        _finish(manual_id, "Something went wrong while reading this manual. Delete it and try again.")


def _read(data: bytes) -> tuple[list[Chunk], np.ndarray]:
    """PDF -> passages and their vectors."""
    chunks = build_chunks(pdf.read_pages(data))
    return chunks, models.embed_passages([c.search_text for c in chunks]) if chunks else np.zeros((0, config.EMBEDDING_DIM), dtype=np.float32)


def _store(conn: psycopg.Connection, manual_id: UUID, chunks: list[Chunk], vectors: np.ndarray) -> None:
    conn.execute("DELETE FROM chunks WHERE manual_id = %s", (manual_id,))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO chunks (manual_id, position, page, heading, text, embedding) VALUES (%s, %s, %s, %s, %s, %s)",
            [(manual_id, i, c.page, c.heading, c.text, v) for i, (c, v) in enumerate(zip(chunks, vectors))],
        )
    conn.execute("UPDATE manuals SET status = 'ready', error = NULL WHERE id = %s", (manual_id,))


def _finish(manual_id: UUID, error: str) -> None:
    with db.pool.connection() as conn:
        conn.execute("UPDATE manuals SET status = 'failed', error = %s WHERE id = %s", (error, manual_id))


def list_all(conn: psycopg.Connection, user_id: int) -> list[dict]:
    """The user's own manuals, newest first, then the samples."""
    return conn.execute(f"SELECT {COLUMNS} FROM manuals WHERE user_id = %s OR user_id IS NULL "
                        "ORDER BY (sample->>'order')::int NULLS FIRST, created_at DESC, id", (user_id,)).fetchall()


def get(conn: psycopg.Connection, user_id: int, manual_id: UUID, ready: bool = False) -> dict:
    """One of the user's own manuals, or a sample."""
    manual = conn.execute(f"SELECT {COLUMNS} FROM manuals WHERE id = %s AND (user_id = %s OR user_id IS NULL)", (manual_id, user_id)).fetchone()
    if manual is None:
        raise ManualNotFound()
    if ready and manual["status"] != "ready":
        raise ManualNotReady()
    return manual


def rename(conn: psycopg.Connection, user_id: int, manual_id: UUID, title: str) -> dict:
    manual = conn.execute(f"UPDATE manuals SET title = %s WHERE id = %s AND user_id = %s RETURNING {COLUMNS}", (title, manual_id, user_id)).fetchone()
    if manual is None:
        raise ManualNotFound()
    return manual


def delete(conn: psycopg.Connection, user_id: int, manual_id: UUID) -> None:
    """Removes the file, its text and its vectors (ON DELETE CASCADE)."""
    if conn.execute("DELETE FROM manuals WHERE id = %s AND user_id = %s", (manual_id, user_id)).rowcount == 0:
        raise ManualNotFound()
    with _files_lock:
        _files.pop(manual_id, None)


# The last two PDFs, so turning pages doesn't fetch the whole file from the database each time.
_files: OrderedDict[UUID, bytes] = OrderedDict()
_files_lock = threading.Lock()


def read_file(conn: psycopg.Connection, manual_id: UUID) -> bytes:
    """The PDF. Callers check first that the user may read the manual."""
    with _files_lock:
        if manual_id in _files:
            _files.move_to_end(manual_id)
            return _files[manual_id]
    row = conn.execute("SELECT pdf FROM manual_files WHERE manual_id = %s", (manual_id,)).fetchone()
    if row is None:
        raise ManualNotFound()
    with _files_lock:
        _files[manual_id] = row["pdf"]
        while len(_files) > 2:
            _files.popitem(last=False)
    return row["pdf"]


def page_image(conn: psycopg.Connection, user_id: int, manual_id: UUID, number: int) -> bytes:
    manual = get(conn, user_id, manual_id)
    if not 1 <= number <= manual["page_count"]:
        raise PageNotFound()
    return pdf.page_image(read_file(conn, manual_id), number)
