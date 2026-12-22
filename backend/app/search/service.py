"""Search inside one manual: loads its passages, ranks them, and shapes the results."""

from __future__ import annotations

import threading
from collections import OrderedDict
from uuid import UUID

import psycopg

from app.errors import InvalidQuery
from app.search import models
from app.search.chunking import Chunk
from app.search.keyword import KeywordIndex
from app.search.pipeline import CANDIDATES, candidates, rank_pages
from app.search.tokenizer import query_terms

MIN_QUERY, MAX_QUERY = 2, 300


class IndexCache:
    """Keyword indexes of recently used manuals. A ready manual's text never changes, so entries can't go stale."""

    def __init__(self, size: int = 16) -> None:
        self._size, self._lock = size, threading.Lock()
        self._items: OrderedDict[UUID, tuple[list[Chunk], KeywordIndex]] = OrderedDict()

    def get(self, conn: psycopg.Connection, manual_id: UUID) -> tuple[list[Chunk], KeywordIndex]:
        with self._lock:
            if manual_id in self._items:
                self._items.move_to_end(manual_id)
                return self._items[manual_id]
        rows = conn.execute("SELECT page, heading, text FROM chunks WHERE manual_id = %s ORDER BY position", (manual_id,))
        chunks = [Chunk(**row) for row in rows]
        item = (chunks, KeywordIndex([c.search_text for c in chunks]))
        with self._lock:
            self._items[manual_id] = item
            while len(self._items) > self._size:
                self._items.popitem(last=False)
        return item


cache = IndexCache()


def clean_query(text: str) -> str:
    text = " ".join(text.replace("\x00", " ").split())
    if len(text) < MIN_QUERY:
        raise InvalidQuery("Describe the problem in a few words.")
    if len(text) > MAX_QUERY:
        raise InvalidQuery(f"Please keep it under {MAX_QUERY} characters.")
    return text


def search(conn: psycopg.Connection, manual_id: UUID, query: str, limit: int = 5) -> list[dict]:
    """The caller has already checked that the manual belongs to the user and is ready."""
    query = clean_query(query)
    chunks, keyword = cache.get(conn, manual_id)
    # Exact search over one manual's vectors: a few hundred rows, so no approximate index is needed.
    rows = conn.execute("SELECT position FROM chunks WHERE manual_id = %s ORDER BY embedding <=> %s, position LIMIT %s",
                        (manual_id, models.embed_query(query), CANDIDATES))
    order = candidates(query, keyword, [row["position"] for row in rows])
    hits = rank_pages(query, chunks, order, models.rerank_scores, limit)
    words = [word for word, _ in query_terms(query, natural_language=True)]
    return [{"page": h.page, "heading": chunks[h.position].heading, "text": chunks[h.position].text,
             "match": h.match, "matched_words": words} for h in hits]
