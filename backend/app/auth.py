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
SessionCookie = Annotated[str | None, Cookie(alias=config.COOKIE_NAME)]

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))  # checked when the email is unknown, so timing gives nothing away


class Attempts:
    """Counts recent attempts in memory (per server process)."""

    def __init__(self, limit: int, seconds: int, *message: str) -> None:
        self.limit, self.seconds, self.message = limit, seconds, message
        self._lock = threading.Lock()
        self._times: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.seconds
        return [t for t in self._times.get(key, []) if t > cutoff]

    def check(self, key: str) -> None:
        with self._lock:
            if len(self._recent(key)) >= self.limit:
                raise TooManyAttempts(*self.message)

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


failed_logins = Attempts(config.LOGIN_ATTEMPTS, config.LOGIN_WINDOW_SECONDS)
new_guests = Attempts(config.GUESTS_PER_HOUR, 3600, "Too many guests from your network right now. Please try again later, or create an account.")


def _hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def start_session(conn: psycopg.Connection, user: dict) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")
    conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + make_interval(hours => %s))",
                 (_hash_token(token), user["id"], config.SESSION_DAYS * 24 if user["email"] else config.GUEST_HOURS))
    return token


def end_session(conn: psycopg.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_hash_token(token),))


def sign_up(conn: psycopg.Connection, email: str, password: str, token: str | None = None) -> dict:
    """A guest who signs up keeps their manuals and conversations: the same account gets an email and a password."""
    login = (email, _hasher.hash(password))
    guest = find_user(conn, token)
    try:
        if guest and guest["email"] is None:
            end_session(conn, token)
            return conn.execute("UPDATE users SET email = %s, password_hash = %s WHERE id = %s RETURNING id, email", (*login, guest["id"])).fetchone()
        return conn.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id, email", login).fetchone()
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


def add_guest(conn: psycopg.Connection, address: str) -> dict:
    new_guests.check(address)
    new_guests.add(address)
    conn.execute("DELETE FROM users WHERE email IS NULL AND created_at < now() - make_interval(hours => %s)", (config.GUEST_HOURS,))
    return conn.execute("INSERT INTO users DEFAULT VALUES RETURNING id, email").fetchone()


def find_user(conn: psycopg.Connection, token: str | None) -> dict | None:
    return conn.execute(
        "SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = %s AND s.expires_at > now()",
        (_hash_token(token),),
    ).fetchone() if token else None


def current_user(conn: Conn, techfix_session: SessionCookie = None) -> dict:
    user = find_user(conn, techfix_session)
    if user is None:
        raise NotLoggedIn()
    return user


User = Annotated[dict, Depends(current_user)]
