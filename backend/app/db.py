"""Postgres connection pool and schema."""

from __future__ import annotations

from collections.abc import Iterator

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app import config

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS users (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         text,  -- a guest has no email and no password
    password_hash text,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (lower(email));

-- Only a hash of the cookie is stored, so a leaked database can't be used to log in.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash bytea PRIMARY KEY,
    user_id    bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sessions_user ON sessions (user_id);

CREATE TABLE IF NOT EXISTS manuals (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    bigint REFERENCES users ON DELETE CASCADE,  -- empty for the samples, which everyone can read
    title      text NOT NULL,
    sha256     bytea NOT NULL,
    page_count integer NOT NULL CHECK (page_count > 0),
    status     text NOT NULL DEFAULT 'processing' CHECK (status IN ('processing', 'ready', 'failed')),
    error      text,
    created_at timestamptz NOT NULL DEFAULT now(),
    sample     jsonb,
    UNIQUE (user_id, sha256)
);

-- The PDF is kept apart from `manuals` so listing manuals never reads the files.
CREATE TABLE IF NOT EXISTS manual_files (
    manual_id uuid PRIMARY KEY REFERENCES manuals ON DELETE CASCADE,
    pdf       bytea NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    manual_id uuid NOT NULL REFERENCES manuals ON DELETE CASCADE,
    position  integer NOT NULL,
    page      integer NOT NULL,
    heading   text NOT NULL,
    text      text NOT NULL,
    embedding vector({config.EMBEDDING_DIM}) NOT NULL,
    PRIMARY KEY (manual_id, position)
);

CREATE TABLE IF NOT EXISTS chats (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    manual_id  uuid NOT NULL REFERENCES manuals ON DELETE CASCADE,
    user_id    bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_chats_manual ON chats (manual_id);

CREATE TABLE IF NOT EXISTS messages (
    chat_id  uuid NOT NULL REFERENCES chats ON DELETE CASCADE,
    position integer NOT NULL,
    body     jsonb NOT NULL,
    PRIMARY KEY (chat_id, position)
);

-- Today's guided-help turns. No link to users: deleting an account must not reset the site-wide limit.
CREATE TABLE IF NOT EXISTS ai_usage (
    day     date NOT NULL,
    user_id bigint NOT NULL,
    turns   integer NOT NULL,
    PRIMARY KEY (day, user_id)
);

-- Brings databases made before guests and shared samples up to date. Does nothing on newer ones.
ALTER TABLE users ALTER COLUMN email DROP NOT NULL, ALTER COLUMN password_hash DROP NOT NULL;
ALTER TABLE manuals ALTER COLUMN user_id DROP NOT NULL, ADD COLUMN IF NOT EXISTS sample jsonb;
ALTER TABLE chats ADD COLUMN IF NOT EXISTS user_id bigint REFERENCES users ON DELETE CASCADE;
UPDATE chats SET user_id = m.user_id FROM manuals m WHERE m.id = chats.manual_id AND chats.user_id IS NULL;
ALTER TABLE chats ALTER COLUMN user_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_chats_user ON chats (user_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_manuals_sample ON manuals (sha256) WHERE user_id IS NULL;
"""

pool: ConnectionPool | None = None


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
    conn.commit()


def open_pool() -> None:
    global pool
    if config.DATABASE_URL:
        url = config.DATABASE_URL
    else:
        from app import devdb

        url = devdb.url()
    with psycopg.connect(url, connect_timeout=10) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(7230041)")  # two servers starting together must not race
        conn.execute(SCHEMA)
    # Idle connections are closed after a minute: an open one stops hosts such as Railway and Neon from going to sleep.
    pool = ConnectionPool(url, min_size=0, max_size=8, max_idle=60, timeout=10, open=False, configure=_configure,
                          check=ConnectionPool.check_connection, kwargs={"row_factory": dict_row})
    pool.open(wait=True)


def close_pool() -> None:
    global pool
    if pool is not None:
        pool.close()
        pool = None


def get_conn() -> Iterator[psycopg.Connection]:
    """FastAPI dependency: one connection per request; commits on success, rolls back on any error."""
    with pool.connection() as conn:
        yield conn
