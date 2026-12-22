import io

import numpy as np
import pytest
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas

from app import config, manuals
from tests.conftest import SAMPLE, fake_vector, upload, wait_until_done


def make_pdf(*pages: str, **options) -> bytes:
    out = io.BytesIO()
    canvas = Canvas(out, **options)
    for text in pages:
        canvas.drawString(72, 700, text)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def test_upload_becomes_ready_and_is_listed(anna, washer):
    assert washer["page_count"] == 8
    assert washer["title"] == "AquaSpin AS-700 washing machine"
    assert [m["id"] for m in anna.get("/manuals").json()] == [washer["id"]]


def test_sample_manual_button(anna):
    manual = anna.post("/manuals/sample").json()
    assert wait_until_done(anna, manual["id"])["status"] == "ready"


@pytest.mark.parametrize(("query", "page"), [
    ("Water stays in the drum", 7),
    ("What does error code E50 mean?", 8),
    ("remove the transport bolts", 4),
    ("child lock key symbol", 5),
])
def test_search_finds_the_right_page(anna, washer, query, page):
    results = anna.post(f"/manuals/{washer['id']}/search", json={"query": query}).json()["results"]
    assert results[0]["page"] == page
    assert len({r["page"] for r in results}) == len(results) <= 5
    assert results[0]["match"] != "weak"


def test_empty_and_long_queries_are_rejected(anna, washer):
    for query in ("", "   ", "x", "a" * 400):
        assert anna.post(f"/manuals/{washer['id']}/search", json={"query": query}).status_code == 400


def test_page_pictures(anna, washer):
    picture = anna.get(f"/manuals/{washer['id']}/pages/1")
    assert picture.headers["content-type"] == "image/webp" and picture.content[8:12] == b"WEBP"
    for number in (0, 9):
        assert anna.get(f"/manuals/{washer['id']}/pages/{number}").status_code == 404


def test_other_people_cannot_reach_a_manual(anna, ben, washer):
    path = f"/manuals/{washer['id']}"
    assert ben.get("/manuals").json() == []
    assert ben.get(path).status_code == 404
    assert ben.get(f"{path}/pages/1").status_code == 404
    assert ben.post(f"{path}/search", json={"query": "drain"}).status_code == 404
    assert ben.patch(path, json={"title": "mine"}).status_code == 404
    assert ben.delete(path).status_code == 404
    assert anna.get(path).json()["title"] == washer["title"]


def test_everything_needs_a_login(new_client, washer):
    visitor, path = new_client(), f"/manuals/{washer['id']}"
    assert visitor.get("/manuals").status_code == 401
    assert upload(visitor).status_code == 401
    assert visitor.get(f"{path}/pages/1").status_code == 401
    assert visitor.post(f"{path}/search", json={"query": "drain"}).status_code == 401
    assert visitor.delete(path).status_code == 401


def test_same_file_twice_is_refused_but_two_people_may_have_it(anna, ben, washer):
    assert upload(anna).status_code == 409
    assert upload(ben).status_code == 201


def test_bad_files_get_a_clear_message(anna, monkeypatch):
    assert "PDF" in upload(anna, b"hello", "notes.txt").json()["error"]["message"]
    assert upload(anna, b"").status_code == 400
    assert "damaged" in upload(anna, b"%PDF-1.7 broken").json()["error"]["message"]
    locked = make_pdf("secret", encrypt=StandardEncryption("password", ownerPassword="owner"))
    assert "password" in upload(anna, locked).json()["error"]["message"]
    monkeypatch.setattr(config, "MAX_PAGES", 2)
    assert "3 pages" in upload(anna, make_pdf("a", "b", "c")).json()["error"]["message"]
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 0)
    assert upload(anna, SAMPLE).status_code == 413
    assert anna.get("/manuals").json() == []


def test_manual_limit(anna, washer, monkeypatch):
    monkeypatch.setattr(config, "MAX_MANUALS_PER_USER", 1)
    assert upload(anna, make_pdf("another manual")).status_code == 409


def test_scanned_manual_fails_with_an_explanation(anna):
    manual = upload(anna, make_pdf("")).json()
    done = wait_until_done(anna, manual["id"])
    assert done["status"] == "failed" and "scanned" in done["error"]
    assert anna.post(f"/manuals/{manual['id']}/search", json={"query": "anything"}).status_code == 409


def test_rename_and_delete_remove_all_data(anna, washer, query_db):
    path = f"/manuals/{washer['id']}"
    assert anna.patch(path, json={"title": " Kitchen washer "}).json()["title"] == "Kitchen washer"
    assert anna.patch(path, json={"title": "  "}).status_code == 422
    assert anna.delete(path).status_code == 204
    assert anna.get(path).status_code == 404
    assert query_db("SELECT count(*) FROM chunks") == query_db("SELECT count(*) FROM manual_files") == [(0,)]


def test_deleting_while_processing_is_safe(anna, washer):
    anna.delete(f"/manuals/{washer['id']}")
    manuals.prepare(washer["id"])  # the background job arrives late


def test_postgres_and_the_benchmark_compare_vectors_the_same_way(washer, query_db):
    """evals/ compares vectors in memory; the app does it in Postgres. Both must give the same order."""
    query = fake_vector("water stays in the drum")
    rows = query_db("SELECT position, embedding::real[] FROM chunks ORDER BY position")
    vectors = np.array([v for _, v in rows], dtype=np.float32)
    in_postgres = [p for (p,) in query_db("SELECT position FROM chunks ORDER BY embedding <=> %s::real[]::vector, position", query.tolist())]
    similarity = vectors @ query
    assert np.allclose(similarity[in_postgres], np.sort(similarity)[::-1], atol=1e-5)
