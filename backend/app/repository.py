"""Data access: the only module that contains SQL. Always parameterized queries."""

from __future__ import annotations

import logging
import sqlite3
from functools import wraps

from app.errors import DatabaseUnavailable, DocumentNotFound, DuplicateDocument

logger = logging.getLogger(__name__)

COLUMNS = ("name", "category", "description", "content", "created_at", "updated_at")


def _db_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except sqlite3.OperationalError as e:
            logger.exception("database operation failed")
            raise DatabaseUnavailable() from e

    return wrapper



@_db_errors
def create(conn: sqlite3.Connection, doc: dict) -> dict:
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO documents (name, category, description, content, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                tuple(doc[c] for c in COLUMNS),
            )
    except sqlite3.IntegrityError as e:
        raise DuplicateDocument(doc["name"]) from e
    return get(conn, cur.lastrowid)


@_db_errors
def get(conn: sqlite3.Connection, doc_id: int) -> dict:
    row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if row is None:
        raise DocumentNotFound(doc_id)
    return dict(row)


@_db_errors
def list_page(conn: sqlite3.Connection, category: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
    where, params = ("WHERE category = ? COLLATE NOCASE", [category]) if category else ("", [])
    total = conn.execute(f"SELECT COUNT(*) FROM documents {where}", params).fetchone()[0]
    rows = conn.execute(f"SELECT * FROM documents {where} ORDER BY id LIMIT ? OFFSET ?", [*params, limit, offset])
    return [dict(r) for r in rows], total


@_db_errors
def list_all(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM documents ORDER BY id")]


@_db_errors
def count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]


@_db_errors
def categories(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT category FROM documents ORDER BY category")]


@_db_errors
def update(conn: sqlite3.Connection, doc_id: int, fields: dict) -> dict:
    get(conn, doc_id)  # 404 if missing
    assignments = ", ".join(f"{k} = ?" for k in fields)
    try:
        with conn:
            conn.execute(f"UPDATE documents SET {assignments} WHERE id = ?", (*fields.values(), doc_id))
    except sqlite3.IntegrityError as e:
        raise DuplicateDocument(fields.get("name", "")) from e
    return get(conn, doc_id)


@_db_errors
def delete(conn: sqlite3.Connection, doc_id: int) -> None:
    with conn:
        cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    if cur.rowcount == 0:
        raise DocumentNotFound(doc_id)


@_db_errors
def ping(conn: sqlite3.Connection) -> None:
    conn.execute("SELECT 1").fetchone()
