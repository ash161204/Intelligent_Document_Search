"""The two local models (ONNX, CPU only, no PyTorch): sentence embeddings and a cross-encoder re-ranker.

Both load on first use. Nothing a user uploads or types is sent anywhere by this module.
"""

from __future__ import annotations

import threading

import numpy as np

from app import config

_lock = threading.Lock()
# Without its memory arena, ONNX gives memory back after each call: a little slower, but it fits a 512 MB server.
_OPTIONS = {"cache_dir": config.MODEL_CACHE_DIR, "threads": config.MODEL_THREADS, "enable_cpu_mem_arena": False}
_embedder = None
_reranker = None


def embedder():
    global _embedder
    with _lock:
        if _embedder is None:
            from fastembed import TextEmbedding

            _embedder = TextEmbedding(config.EMBEDDING_MODEL, **_OPTIONS)
    return _embedder


def reranker():
    global _reranker
    with _lock:
        if _reranker is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            _reranker = TextCrossEncoder(config.RERANK_MODEL, **_OPTIONS)
    return _reranker


def _unit(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-12)


def embed_passages(texts: list[str], batch_size: int = 16) -> np.ndarray:
    if not texts:
        return np.zeros((0, config.EMBEDDING_DIM), dtype=np.float32)
    return _unit(np.array(list(embedder().embed(texts, batch_size=batch_size)), dtype=np.float32))


def embed_query(text: str) -> np.ndarray:
    # BGE models are trained to expect this prefix on questions (not on passages).
    prefixed = f"Represent this sentence for searching relevant passages: {text}"
    return _unit(np.array(next(iter(embedder().embed([prefixed]))), dtype=np.float32))


def rerank_scores(query: str, passages: list[str]) -> list[float]:
    return [float(s) for s in reranker().rerank(query, passages, batch_size=8)] if passages else []


def warm_up() -> None:
    embed_query("warm up")
    rerank_scores("warm up", ["warm up"])
