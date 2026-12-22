from app import config


def test_sign_up_logs_in_and_log_out_ends_the_session(anna):
    assert anna.get("/auth/me").json()["email"] == "anna@example.com"
    old_cookie = anna.cookies[config.COOKIE_NAME]
    assert anna.post("/auth/logout").status_code == 204
    assert anna.get("/auth/me").status_code == 401
    anna.cookies.set(config.COOKIE_NAME, old_cookie)  # a copied cookie must stop working too
    assert anna.get("/auth/me").status_code == 401


def test_cookie_is_hidden_from_scripts_and_other_sites(new_client):
    response = new_client().post("/auth/signup", json={"email": "c@example.com", "password": "long enough"})
    header = response.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header


def test_login_ignores_email_case_and_rejects_wrong_password(anna, new_client):
    browser = new_client()
    assert browser.post("/auth/login", json={"email": "ANNA@example.com", "password": "correct horse"}).status_code == 200
    wrong = browser.post("/auth/login", json={"email": "anna@example.com", "password": "nope"})
    unknown = browser.post("/auth/login", json={"email": "nobody@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # doesn't reveal which emails have accounts


def test_same_email_cannot_sign_up_twice(anna, new_client):
    response = new_client().post("/auth/signup", json={"email": "Anna@example.com", "password": "another one"})
    assert response.status_code == 409


def test_weak_password_and_bad_email_are_rejected(new_client):
    assert new_client().post("/auth/signup", json={"email": "d@example.com", "password": "short"}).status_code == 422
    assert new_client().post("/auth/signup", json={"email": "not-an-email", "password": "long enough"}).status_code == 422


def test_too_many_wrong_passwords_are_blocked(anna, new_client):
    browser = new_client()
    for _ in range(config.LOGIN_ATTEMPTS):
        assert browser.post("/auth/login", json={"email": "anna@example.com", "password": "nope"}).status_code == 401
    assert browser.post("/auth/login", json={"email": "anna@example.com", "password": "correct horse"}).status_code == 429


def test_passwords_and_session_tokens_are_not_stored_readably(anna, query_db):
    [(password_hash,)] = query_db("SELECT password_hash FROM users")
    [(token_hash,)] = query_db("SELECT token_hash FROM sessions")
    assert password_hash.startswith("$argon2id$")
    assert bytes(token_hash) != anna.cookies[config.COOKIE_NAME].encode()


def test_deleting_the_account_deletes_everything(anna, washer, query_db):
    assert anna.delete("/auth/me").status_code == 204
    for table in ("users", "sessions", "manuals", "manual_files", "chunks"):
        assert query_db(f"SELECT count(*) FROM {table}") == [(0,)], table
