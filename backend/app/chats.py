"""Saved guided conversations, daily limits, and streaming one turn to the browser."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from app import agent, config, db, manuals, pdf
from app.errors import AiLimit, AiOff, AppError, ChatNotFound
from app.search import service

logger = logging.getLogger(__name__)
MAX_TURNS = 30


def get(conn: psycopg.Connection, user_id: int, chat_id: UUID) -> dict:
    chat = conn.execute("SELECT id, manual_id FROM chats WHERE id = %s AND user_id = %s", (chat_id, user_id)).fetchone()
    if chat is None:
        raise ChatNotFound()
    rows = conn.execute("SELECT body FROM messages WHERE chat_id = %s ORDER BY position", (chat_id,))
    return {**chat, "messages": [r["body"] for r in rows]}


def _count_turn(conn: psycopg.Connection, user: dict) -> None:
    """Every turn costs AI quota, so there is a limit per person and one for the whole site."""
    conn.execute("DELETE FROM ai_usage WHERE day < current_date")
    conn.execute("INSERT INTO ai_usage (day, user_id, turns) VALUES (current_date, %s, 1) "
                 "ON CONFLICT (day, user_id) DO UPDATE SET turns = ai_usage.turns + 1", (user["id"],))
    used = conn.execute("SELECT sum(turns) AS everyone, sum(turns) FILTER (WHERE user_id = %s) AS mine FROM ai_usage", (user["id"],)).fetchone()
    limit = config.AI_TURNS_PER_USER if user["email"] else config.AI_TURNS_PER_GUEST
    if used["mine"] > limit or used["everyone"] > config.AI_TURNS_TOTAL:
        raise AiLimit()  # rolls the count back


def begin(conn: psycopg.Connection, user: dict, manual_id: UUID, text: str, chat: dict | None = None) -> Iterator[str]:
    """Checks everything that can go wrong up front, then returns the stream."""
    if not config.llm_enabled():
        raise AiOff()
    manual = manuals.get(conn, user["id"], manual_id, ready=True)
    text = service.clean_query(text)
    messages = chat["messages"] if chat else []
    if len(messages) >= 2 * MAX_TURNS:
        raise AiLimit("This conversation is very long. Please start a new one.")
    _count_turn(conn, user)
    return _stream(user["id"], manual, text, chat["id"] if chat else None, messages)


def _tools(manual_id: UUID) -> agent.Tools:
    def search(query: str) -> list[dict]:
        with db.pool.connection() as conn:
            return service.search(conn, manual_id, query)

    def picture(page: int) -> bytes:
        with db.pool.connection() as conn:
            data = manuals.read_file(conn, manual_id)
        return pdf.page_image(data, page, "JPEG", width=800)  # enough to read labels; larger pictures use up the AI quota

    return agent.Tools(search, picture)


def _stream(user_id: int, manual: dict, text: str, chat_id: UUID | None, messages: list[dict]) -> Iterator[str]:
    """One JSON object per line: progress..., then a reply or an error."""
    def line(kind: str, **data) -> str:
        return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"

    user_message = {"role": "user", "text": text}
    earlier = [{"match": "possible", **s} for m in messages[-4:] if m["role"] == "assistant" for s in m["sources"]]
    try:
        reply: dict = {}
        for event in agent.run(_tools(manual["id"]), manual["title"], [*messages, user_message], earlier):
            if isinstance(event, str):
                yield line("progress", text=event)
            else:
                reply = {"role": "assistant", **event}
        with db.pool.connection() as conn:  # saved together, so a failed turn leaves nothing half done
            if chat_id is None:
                chat_id = conn.execute("INSERT INTO chats (manual_id, user_id) VALUES (%s, %s) RETURNING id", (manual["id"], user_id)).fetchone()["id"]
            for i, message in enumerate((user_message, reply)):
                conn.execute("INSERT INTO messages (chat_id, position, body) VALUES (%s, %s, %s)", (chat_id, len(messages) + i, Jsonb(message)))
        yield line("reply", chat_id=str(chat_id), message=reply)
    except AppError as e:
        yield line("error", message=e.message)
    except Exception:  # noqa: BLE001 - the response has already started, so report the problem inside it
        logger.exception("guided help failed")
        yield line("error", message="Something went wrong. Please try again.")
