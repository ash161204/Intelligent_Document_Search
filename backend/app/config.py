"""Application settings, read from environment variables with sensible defaults."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def db_path() -> str:
    """Read at call time so tests (and Docker) can point at a different database."""
    return os.getenv("DB_PATH", str(DATA_DIR / "app.db"))


SAMPLE_DOCUMENTS = DATA_DIR / "sample_documents.json"
STOPWORDS_FILE = DATA_DIR / "stopwords.txt"
SEED_ON_STARTUP = _flag("SEED_ON_STARTUP", "true")

# Keyword ranking (field-weighted BM25)
BM25_K1 = float(os.getenv("BM25_K1", "1.5"))
BM25_B = float(os.getenv("BM25_B", "0.75"))
FIELD_WEIGHTS = {"name": 3.0, "category": 2.0, "description": 1.5, "content": 1.0}

# Semantic search (embeddings)
SEMANTIC_ENABLED = _flag("SEMANTIC_ENABLED", "true")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
SEMANTIC_MIN_SCORE = float(os.getenv("SEMANTIC_MIN_SCORE", "0.32"))  # nonsense queries peak ~0.26 on the sample set
MIN_TERM_COVERAGE = 0.5  # keyword-only hits must match at least half of a multi-word query
CHUNK_SENTENCES = 4
CHUNK_OVERLAP = 1

# Hybrid fusion + re-ranking
RRF_K = int(os.getenv("RRF_K", "60"))
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
RERANK_CANDIDATES = 20

# Optional LLM (OpenRouter, OpenAI-compatible API)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))

# Query limits
MIN_QUERY_LENGTH = 2
MAX_QUERY_LENGTH = 300
SHORT_DESCRIPTION_LENGTH = 160

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",") if o.strip()]


def llm_enabled() -> bool:
    return bool(OPENROUTER_API_KEY)
