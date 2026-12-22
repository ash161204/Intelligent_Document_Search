"""What only matters on a public server."""

from uuid import UUID

import pytest
from starlette.testclient import TestClient

from app import config, manuals, web
from tests.conftest import SAMPLE, upload


@pytest.fixture
def website(running_app, tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>TechFix</title>")
    (tmp_path / "assets" / "app-1a2b.js").write_text("1")
    return TestClient(web.build(tmp_path))  # not entered: the app is already started


def test_one_server_gives_website_and_api(website):
    for path in ("/", "/manuals/123"):
        page = website.get(path)
        assert "TechFix" in page.text and page.headers["cache-control"] == "no-cache" and "content-security-policy" in page.headers
    assert "immutable" in website.get("/assets/app-1a2b.js").headers["cache-control"]
    assert website.get("/assets/old.js").status_code == 404
    assert website.get("/api/health").json()["status"] == "ok"
    assert website.get("/api/nothing").status_code == 404


def test_uploads_stop_before_the_database_is_full(anna, monkeypatch):
    monkeypatch.setattr(config, "MAX_DATABASE_MB", 1)
    assert upload(anna).status_code == 507
    monkeypatch.setattr(config, "MAX_DATABASE_MB", 100_000)
    assert upload(anna).status_code == 201


def test_made_up_address_does_not_get_around_the_login_limit(anna, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_IP_HEADER", "X-Forwarded-For")
    codes = [anna.post("/auth/login", json={"email": "anna@example.com", "password": "wrong one"},
                       headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"}).status_code for i in range(config.LOGIN_ATTEMPTS + 1)]
    assert codes[-1] == 429


def test_deleted_manual_is_forgotten_at_once(anna, washer):
    path = f"/manuals/{washer['id']}"
    assert anna.get(f"{path}/pages/1").status_code == 200
    assert manuals._files[UUID(washer["id"])] == SAMPLE
    anna.delete(path)
    assert UUID(washer["id"]) not in manuals._files and anna.get(f"{path}/pages/1").status_code == 404
