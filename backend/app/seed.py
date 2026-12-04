"""Load the sample documents into an empty database (idempotent)."""

from __future__ import annotations

import json
import logging

from app import config, repository
from app.db import connect
from app.errors import AppError, DuplicateDocument
from app.services.documents import now_iso

logger = logging.getLogger(__name__)


def seed_if_empty() -> int:
    conn = connect()
    try:
        if repository.count(conn) > 0:
            return 0
        docs = json.loads(config.SAMPLE_DOCUMENTS.read_text(encoding="utf-8"))
        added = 0
        for d in docs:
            ts = now_iso()
            try:
                repository.create(conn, {**d, "created_at": ts, "updated_at": ts})
                added += 1
            except DuplicateDocument:
                continue
        logger.info("seeded %d sample documents", added)
        return added
    except AppError as e:
        logger.error("seeding skipped: %s", e.message)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from app.db import init_db

    init_db()
    print(f"Added {seed_if_empty()} documents.")
