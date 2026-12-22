"""Tests run against a real Postgres + pgvector. The two models are replaced by small fakes, so tests are fast and offline."""

import os
import time
import zlib

# Set to empty, not removed: otherwise a developer's .env file would switch these on.
os.environ["GROQ_API_KEY"] = os.environ["LANGSMITH_TRACING"] = os.environ["LANGSMITH_API_KEY"] = ""

import numpy as np  # noqa: E402
import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth, config, db, manuals  # noqa: E402
from app.main import app  # noqa: E402
from app.search import models  # noqa: E402
from app.search.tokenizer import tokenize  # noqa: E402

SAMPLE = (config.SAMPLES_FILE.parent / "aquaspin-as-700.pdf").read_bytes()


def fake_vector(text: str) -> np.ndarray:
    v = np.full(config.EMBEDDING_DIM, 1e-3, dtype=np.float32)
    for word in tokenize(text):
        v[zlib.crc32(word.encode()) % config.EMBEDDING_DIM] += 1
    return v / np.linalg.norm(v)


def fake_scores(query: str, passages: list[str]) -> list[float]:
    wanted = set(tokenize(query))
    return [float(len(wanted & set(tokenize(p)))) - 1 for p in passages]


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    """TEST_DATABASE_URL (as in CI), or a throwaway local Postgres."""
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        yield url
        return
    import pixeltable_pgserver

    server = pixeltable_pgserver.get_server(str(tmp_path_factory.mktemp("pg")), cleanup_mode="stop")
    yield server.get_uri()
    server.cleanup()


@pytest.fixture(scope="session")
def running_app(database_url):
    patch = pytest.MonkeyPatch()
    patch.setattr(config, "DATABASE_URL", database_url)
    patch.setattr(manuals, "sync_samples", lambda: None)  # test_samples.py adds them where they are needed
    patch.setattr(models, "embed_passages", lambda texts, batch_size=16: np.stack([fake_vector(t) for t in texts]))
    patch.setattr(models, "embed_query", fake_vector)
    patch.setattr(models, "rerank_scores", fake_scores)
    with TestClient(app):
        yield app
    patch.undo()


@pytest.fixture
def new_client(running_app):
    """Makes separate browsers (each with its own cookies) over an empty database."""
    with db.pool.connection() as conn:
        conn.execute("TRUNCATE users, ai_usage RESTART IDENTITY CASCADE")
    auth.failed_logins.clear()
    auth.new_guests.clear()
    return lambda: TestClient(running_app)  # not entered: the app is already started


@pytest.fixture
def anna(new_client):
    client = new_client()
    assert client.post("/auth/signup", json={"email": "anna@example.com", "password": "correct horse"}).status_code == 201
    return client


@pytest.fixture
def ben(new_client, anna):
    client = new_client()
    assert client.post("/auth/signup", json={"email": "ben@example.com", "password": "battery staple"}).status_code == 201
    return client


def upload(client, data=SAMPLE, name="washer.pdf"):
    return client.post("/manuals", files={"file": (name, data, "application/pdf")})


def wait_until_done(client, manual_id, seconds=30):
    for _ in range(int(seconds / 0.05)):
        manual = client.get(f"/manuals/{manual_id}").json()
        if manual["status"] != "processing":
            return manual
        time.sleep(0.05)
    raise AssertionError("manual is still processing")


@pytest.fixture
def washer(anna):
    manual = upload(anna).json()
    done = wait_until_done(anna, manual["id"])
    assert done["status"] == "ready", done
    return done


@pytest.fixture
def query_db(database_url):
    def run(sql, *params):
        with psycopg.connect(database_url) as conn:
            return conn.execute(sql, params).fetchall()

    return run
