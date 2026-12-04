"""Holds the in-memory indexes. Rebuilt lazily after any write (create/update/delete marks it stale)."""

from __future__ import annotations

import logging
import sqlite3
import threading

from app import config, repository
from app.search.keyword import KeywordIndex
from app.search.rerank import CrossEncoderReranker
from app.search.semantic import SemanticHit, SemanticIndex

logger = logging.getLogger(__name__)


class SearchEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stale = True
        self.version = 0
        self.docs: dict[int, dict] = {}
        self.keyword = KeywordIndex()
        self.semantic = SemanticIndex() if config.SEMANTIC_ENABLED else None
        self.reranker = CrossEncoderReranker()

    def mark_stale(self) -> None:
        with self._lock:
            self._stale = True

    def warm_up_async(self) -> None:
        if self.semantic is not None:
            threading.Thread(target=self.semantic.load, name="load-embedding-model", daemon=True).start()

    def ensure_fresh(self, conn: sqlite3.Connection) -> None:
        with self._lock:
            if self._stale:
                docs = repository.list_all(conn)
                self.docs = {d["id"]: d for d in docs}
                self.keyword.build(docs)
                self.version += 1
                self._stale = False
                logger.info("keyword index rebuilt (%d documents)", len(docs))

    @property
    def semantic_status(self) -> str:
        return "disabled" if self.semantic is None else self.semantic.status

    def semantic_hits(self, text: str) -> list[SemanticHit] | None:
        """None when semantic search is disabled or the model couldn't load."""
        if self.semantic is None or not self.semantic.load():
            return None
        with self._lock:
            if self.semantic.built_version != self.version:
                self.semantic.build(list(self.docs.values()), self.version)
            return self.semantic.search(text)


engine = SearchEngine()
