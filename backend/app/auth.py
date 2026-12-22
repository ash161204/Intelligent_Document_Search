"""Accounts and login. The browser holds a random token in an HttpOnly cookie; the database holds its hash."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from typing import Annotated

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends

from app import config
from app.db import get_conn
from app.errors import EmailTaken, NotLoggedIn, TooManyAttempts, WrongLogin

# scope="function": commit before the response is sent, so the browser's next request sees the change.
Conn = Annotated[psycopg.Connection, Depends(get_conn, scope="function")]

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))  # checked when the email is unknown, so timing gives nothing away


class FailedLogins:
    """Counts recent failures in memory (per server process)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._times: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - config.LOGIN_WINDOW_SECONDS
        return [t for t in self._times.get(key, []) if t > cutoff]

    def check(self, key: str) -> None:
        with self._lock:
            if len(self._recent(key)) >= config.LOGIN_ATTEMPTS:
                raise TooManyAttempts()

    def add(self, key: str) -> None:
        with self._lock:
            if len(self._times) > 10_000:
                self._times = {k: r for k in self._times if (r := self._recent(k))}
            self._times[key] = [*self._recent(key), time.monotonic()]

    def clear(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._times.clear()
            else:
                self._times.pop(key, None)


failed_logins = FailedLogins()


def _hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def start_session(conn: psycopg.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")
    conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + make_interval(days => %s))",
                 (_hash_token(token), user_id, config.SESSION_DAYS))
    return token


def end_session(conn: psycopg.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_hash_token(token),))


def sign_up(conn: psycopg.Connection, email: str, password: str) -> dict:
    try:
        return conn.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id, email",
                            (email, _hasher.hash(password))).fetchone()
    except psycopg.errors.UniqueViolation as e:
        raise EmailTaken() from e


def log_in(conn: psycopg.Connection, email: str, password: str, address: str) -> dict:
    key = f"{email.lower()}|{address}"
    failed_logins.check(key)
    user = conn.execute("SELECT id, email, password_hash FROM users WHERE lower(email) = lower(%s)", (email,)).fetchone()
    try:
        _hasher.verify(user["password_hash"] if user else _DUMMY_HASH, password)
    except VerifyMismatchError as e:
        failed_logins.add(key)
        raise WrongLogin() from e
    if user is None:
        raise WrongLogin()
    failed_logins.clear(key)
    return {"id": user["id"], "email": user["email"]}


def current_user(conn: Conn, techfix_session: Annotated[str | None, Cookie(alias=config.COOKIE_NAME)] = None) -> dict:
    user = techfix_session and conn.execute(
        "SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = %s AND s.expires_at > now()",
        (_hash_token(techfix_session),),
    ).fetchone()
    if not user:
        raise NotLoggedIn()
    return user


User = Annotated[dict, Depends(current_user)]
