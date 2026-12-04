"""Semantic search with sentence embeddings.

Each document becomes several vectors: one for "name: description" and one per content chunk
(sentence-based chunks with overlap). A document's score is its best chunk's cosine similarity,
and that chunk doubles as the explanation snippet.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

import numpy as np

from app import config
from app.search.tokenizer import sentences

logger = logging.getLogger(__name__)


def chunk_sentences(text: str, size: int = config.CHUNK_SENTENCES, overlap: int = config.CHUNK_OVERLAP) -> list[str]:
    if overlap >= size:
        raise ValueError("overlap must be smaller than chunk size")
    sents = sentences(text)
    chunks, i = [], 0
    while i < len(sents):
        chunks.append(" ".join(sents[i : i + size]))
        if i + size >= len(sents):
            break
        i += size - overlap
    return chunks


@dataclass
class SemanticHit:
    doc_id: int
    score: float
    chunk: str


class SemanticIndex:
    def __init__(self, model_name: str = config.EMBEDDING_MODEL) -> None:
        self.model_name = model_name
        self.model = None
        self.error: str | None = None
        self._load_lock = threading.Lock()
        self.built_version = -1
        self.matrix = np.zeros((0, 0), dtype=np.float32)
        self.owners: list[int] = []
        self.texts: list[str] = []

    @property
    def status(self) -> str:
        if self.model is not None:
            return "ready"
        return "unavailable" if self.error else "loading"

    def load(self) -> bool:
        with self._load_lock:
            if self.model is None and self.error is None:
                try:
                    from sentence_transformers import SentenceTransformer

                    self.model = SentenceTransformer(self.model_name, device="cpu")
                    logger.info("embedding model %s loaded", self.model_name)
                except Exception as e:  # noqa: BLE001 - any failure just disables semantic search
                    self.error = f"{type(e).__name__}: {e}"
                    logger.warning("semantic search disabled, model failed to load: %s", self.error)
        return self.model is not None

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)

    def build(self, docs: list[dict], version: int) -> None:
        texts, owners = [], []
        for doc in docs:
            texts.append(f"{doc['name']}: {doc['description']}")
            owners.append(doc["id"])
            for chunk in chunk_sentences(doc["content"]):
                texts.append(chunk)
                owners.append(doc["id"])
        self.matrix = self.encode(texts) if texts else np.zeros((0, 0), dtype=np.float32)
        self.texts, self.owners, self.built_version = texts, owners, version

    def search(self, query: str) -> list[SemanticHit]:
        if not self.texts:
            return []
        sims = self.matrix @ self.encode([query])[0]
        best: dict[int, tuple[float, int]] = {}
        for i, (owner, sim) in enumerate(zip(self.owners, sims)):
            if owner not in best or sim > best[owner][0]:
                best[owner] = (float(sim), i)
        hits = [SemanticHit(doc_id, score, self.texts[i]) for doc_id, (score, i) in best.items()]
        hits.sort(key=lambda h: (-h.score, h.doc_id))
        return hits
