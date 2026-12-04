import os

# Must be set before the app is imported: fast tests without the embedding model, no auto-seeding.
os.environ["SEMANTIC_ENABLED"] = "false"
os.environ["SEED_ON_STARTUP"] = "false"
os.environ.pop("OPENROUTER_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.search.engine import engine  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    engine.mark_stale()
    with TestClient(app) as c:
        yield c
    engine.mark_stale()


@pytest.fixture
def seeded(client):
    seed_if_empty()
    engine.mark_stale()
    return client
