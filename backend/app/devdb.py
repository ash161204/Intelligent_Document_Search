"""A real Postgres + pgvector for development and tests, installed by pip (no Docker or admin rights needed).

Only used when DATABASE_URL is empty. Data lives in backend/.devdb and survives restarts.
"""

from __future__ import annotations

from app import config

_server = None


def url() -> str:
    global _server
    if _server is None:
        try:
            import pixeltable_pgserver
        except ImportError as e:
            raise RuntimeError("Set DATABASE_URL, or install the development database: pip install -r requirements-dev.txt") from e
        config.DEV_DB_DIR.mkdir(parents=True, exist_ok=True)
        _server = pixeltable_pgserver.get_server(str(config.DEV_DB_DIR), cleanup_mode="stop")
    return _server.get_uri()
