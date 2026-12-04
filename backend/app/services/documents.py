"""Document CRUD rules: server-side timestamps, and keeping the search index in sync."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app import repository
from app.schemas import DocumentCreate, DocumentUpdate
from app.search.engine import engine


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create(conn: sqlite3.Connection, payload: DocumentCreate) -> dict:
    ts = now_iso()
    doc = repository.create(conn, {**payload.model_dump(), "created_at": ts, "updated_at": ts})
    engine.mark_stale()
    return doc


def update(conn: sqlite3.Connection, doc_id: int, payload: DocumentUpdate) -> dict:
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return repository.get(conn, doc_id)
    doc = repository.update(conn, doc_id, {**fields, "updated_at": now_iso()})
    engine.mark_stale()
    return doc


def delete(conn: sqlite3.Connection, doc_id: int) -> None:
    repository.delete(conn, doc_id)
    engine.mark_stale()
