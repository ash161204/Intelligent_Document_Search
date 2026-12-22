"""Guests, and the sample manuals everyone shares."""

import json

import psycopg
import pytest

from app import auth, config, db, manuals
from app.search import models
from app.agent import Plan
from tests.conftest import SAMPLE, upload, wait_until_done
from tests.test_guide import OK, reply, script, send  # noqa: F401 - script is a fixture
from tests.test_manuals import make_pdf

SYNC = manuals.sync_samples  # the real one; conftest switches it off for the running app


@pytest.fixture
def guest(new_client):
    client = new_client()
    assert client.post("/auth/guest").json()["email"] is None
    return client


@pytest.fixture
def samples(new_client, tmp_path, monkeypatch):
    """Puts the given PDFs in the samples folder and syncs, as the server does when it starts."""
    monkeypatch.setattr(config, "SAMPLES_FILE", tmp_path / "samples.json")

    def install(**files):
        for name, data in files.items():
            (tmp_path / name).write_bytes(data)
        listed = [{"file": n, "title": n, "credit": "Someone, CC BY-SA 4.0", "source": None, "examples": ["It won't drain"]} for n in files]
        config.SAMPLES_FILE.write_text(json.dumps(listed))
        SYNC()
        with db.pool.connection() as conn:
            rows = conn.execute("SELECT id FROM manuals WHERE status = 'processing' AND user_id IS NULL").fetchall()
        for row in rows:
            manuals.prepare(row["id"])

    return install


def test_guest_can_search_a_sample_but_not_change_it(guest, samples):
    samples(washer=SAMPLE)
    [manual] = guest.get("/manuals").json()
    path = f"/manuals/{manual['id']}"
    assert manual["status"] == "ready" and manual["sample"]["credit"] == "Someone, CC BY-SA 4.0"
    assert guest.post(f"{path}/search", json={"query": "Water stays in the drum"}).json()["results"][0]["page"] == 7
    assert guest.get(f"{path}/pages/1").status_code == 200
    assert guest.patch(path, json={"title": "mine"}).status_code == guest.delete(path).status_code == 404
    assert guest.get(path).json()["title"] == "washer"


def test_samples_still_need_a_login(new_client, guest, samples):
    samples(washer=SAMPLE)
    path = f"/manuals/{guest.get('/manuals').json()[0]['id']}"
    visitor = new_client()
    assert visitor.get("/manuals").status_code == visitor.get(path).status_code == visitor.get(f"{path}/pages/1").status_code == 401


def test_conversations_about_a_sample_are_private(anna, ben, samples, script, query_db):  # noqa: F811
    samples(washer=SAMPLE)
    manual = anna.get("/manuals").json()[0]["id"]
    script(Plan(searches=["water stays in the drum"], needs_picture=False), reply(), OK)
    chat = f"/chats/{send(anna, f'/manuals/{manual}/chats', "it won't drain")[-1]['chat_id']}"
    assert anna.get(chat).status_code == 200
    assert ben.get(chat).status_code == ben.post(f"{chat}/messages", json={"text": "hello"}).status_code == 404
    anna.delete("/auth/me")
    assert query_db("SELECT count(*) FROM chats") == query_db("SELECT count(*) FROM messages") == [(0,)]
    assert len(ben.get("/manuals").json()) == 1


def test_samples_follow_the_folder(guest, samples, query_db):
    samples(washer=SAMPLE, other=make_pdf("Hold the reset button for five seconds."))
    before = guest.get("/manuals").json()
    assert [m["title"] for m in before] == ["washer", "other"]
    samples(washer=SAMPLE, other=make_pdf("A newer edition of this manual."))
    after = guest.get("/manuals").json()
    assert after[0]["id"] == before[0]["id"] and after[1]["id"] != before[1]["id"]
    samples(washer=SAMPLE)
    assert [m["title"] for m in guest.get("/manuals").json()] == ["washer"]
    assert query_db("SELECT count(*) FROM manual_files") == [(1,)]


def test_samples_read_ahead_of_time_are_ready_at_once(guest, samples, monkeypatch):
    samples(washer=SAMPLE)
    manuals.save_sample_passages()
    with db.pool.connection() as conn:
        conn.execute("DELETE FROM manuals")  # as on a new server
    monkeypatch.setattr(models, "embed_passages", lambda *_, **__: pytest.fail("the server shouldn't have to read it"))
    SYNC()
    [manual] = guest.get("/manuals").json()
    assert manual["status"] == "ready"
    assert guest.post(f"/manuals/{manual['id']}/search", json={"query": "Water stays in the drum"}).json()["results"][0]["page"] == 7


def test_every_listed_sample_exists_and_names_its_licence():
    listed = json.loads(config.SAMPLES_FILE.read_text(encoding="utf-8"))
    assert len(listed) == 3
    for sample in listed:
        assert (config.SAMPLES_FILE.parent / sample["file"]).read_bytes()[:5] == b"%PDF-" and sample["examples"]
        assert "CC BY" in sample["credit"] or "made-up" in sample["credit"]


def test_guests_are_separate_and_have_smaller_limits(guest, new_client, script, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "MAX_MANUALS_PER_GUEST", 1)
    manual = wait_until_done(guest, upload(guest).json()["id"])
    refused = upload(guest, make_pdf("another manual"))
    assert refused.status_code == 409 and "create an account" in refused.json()["error"]["message"]
    other = new_client()
    other.post("/auth/guest")
    assert other.get(f"/manuals/{manual['id']}").status_code == 404
    script()
    monkeypatch.setattr(config, "AI_TURNS_PER_GUEST", 0)
    assert guest.post(f"/manuals/{manual['id']}/chats", json={"text": "it won't drain"}).status_code == 429


def test_guest_who_signs_up_keeps_everything(guest, new_client):
    manual = upload(guest).json()["id"]
    old_cookie = guest.cookies[config.COOKIE_NAME]
    login = {"email": "carla@example.com", "password": "long enough"}
    assert guest.post("/auth/signup", json=login).status_code == 201
    assert guest.get("/auth/me").json()["email"] == login["email"]
    assert guest.get(f"/manuals/{manual}").status_code == 200
    copied = new_client()
    copied.cookies.set(config.COOKIE_NAME, old_cookie)
    assert copied.get("/auth/me").status_code == 401


def test_signing_up_with_a_taken_email_leaves_the_guest_as_it_was(anna, new_client):
    client = new_client()
    client.post("/auth/guest")
    assert client.post("/auth/signup", json={"email": "Anna@example.com", "password": "long enough"}).status_code == 409
    assert client.get("/auth/me").json()["email"] is None


def test_old_guests_are_deleted_and_accounts_are_not(anna, guest, query_db):
    upload(guest)
    with db.pool.connection() as conn:
        conn.execute("UPDATE users SET created_at = now() - interval '2 days'")
    guest.post("/auth/guest")
    assert query_db("SELECT count(*), count(email) FROM users") == [(2, 1)]  # anna and the new guest
    assert query_db("SELECT count(*) FROM manuals") == [(0,)]


def test_one_address_cannot_make_endless_guests(new_client, monkeypatch):
    monkeypatch.setattr(auth.new_guests, "limit", 2)
    assert [new_client().post("/auth/guest").status_code for _ in range(3)] == [201, 201, 429]


def test_older_databases_are_brought_up_to_date(anna, washer, database_url, query_db):
    """Undoes the change (as before guests and samples existed), then applies the schema again, as a new version does when it starts."""
    with psycopg.connect(database_url) as conn:
        conn.execute("INSERT INTO chats (manual_id, user_id) SELECT id, user_id FROM manuals")
        conn.execute("ALTER TABLE chats DROP COLUMN user_id; ALTER TABLE manuals DROP COLUMN sample, ALTER COLUMN user_id SET NOT NULL;"
                     "ALTER TABLE users ALTER COLUMN email SET NOT NULL")
        conn.execute(db.SCHEMA)
    assert query_db("SELECT c.user_id = m.user_id FROM chats c JOIN manuals m ON m.id = c.manual_id") == [(True,)]
    assert [m["id"] for m in anna.get("/manuals").json()] == [washer["id"]]
