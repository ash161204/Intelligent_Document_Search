"""Application settings, read from environment variables with sensible defaults."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")  # for running without Docker; real environment variables win
DATA_DIR = BASE_DIR / "data"
WEBSITE_DIR = Path(os.getenv("WEBSITE_DIR", str(BASE_DIR.parent / "frontend" / "dist")))  # used by app/web.py


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


# Empty = start the bundled development Postgres (see app/devdb.py). Always set it in production.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DEV_DB_DIR = Path(os.getenv("DEV_DB_DIR", str(BASE_DIR / ".devdb")))

# Login
SESSION_DAYS = 14
COOKIE_NAME = "techfix_session"
COOKIE_SECURE = _flag("COOKIE_SECURE", "false")  # set to true wherever the site is served over HTTPS
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER", "").strip()  # where the host's proxy puts the visitor's address, e.g. X-Real-IP on Railway
LOGIN_ATTEMPTS = 8  # failed logins allowed per email and address ...
LOGIN_WINDOW_SECONDS = 15 * 60  # ... in this long

# Guests try the site without signing up. Each gets a private account that is deleted a day later.
GUEST_HOURS = 24
GUESTS_PER_HOUR = int(os.getenv("GUESTS_PER_HOUR") or "20")  # from one address
MAX_MANUALS_PER_GUEST = 2

# Uploads
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_PAGES = int(os.getenv("MAX_PAGES", "400"))
MAX_MANUALS_PER_USER = int(os.getenv("MAX_MANUALS_PER_USER", "20"))
MAX_DATABASE_MB = int(os.getenv("MAX_DATABASE_MB") or "0")  # stop accepting uploads above this size; 0 = no limit
SAMPLES_FILE = DATA_DIR / "samples" / "samples.json"  # manuals everyone can use; the PDFs are next to it
STOPWORDS_FILE = DATA_DIR / "stopwords.txt"

# Search (values chosen on the PM209 validation split, see evals/README.md)
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
MODEL_CACHE_DIR = os.getenv("MODEL_CACHE_DIR") or None
MODEL_THREADS = int(os.getenv("MODEL_THREADS", "0")) or None

# Guided help (optional). Groq by default; the other settings allow any OpenAI-compatible provider.
LLM_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or "https://api.groq.com/openai/v1"
LLM_MODEL = os.getenv("LLM_MODEL") or "openai/gpt-oss-120b"  # writes the steps
LLM_FAST_MODEL = os.getenv("LLM_FAST_MODEL") or "openai/gpt-oss-20b"  # plans, and checks the other model
LLM_VISION_MODEL = os.getenv("LLM_VISION_MODEL") or "qwen/qwen3.8-27b"  # reads page pictures
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT") or "40")
AI_TURNS_PER_USER = int(os.getenv("AI_TURNS_PER_USER") or "20")  # a day
AI_TURNS_PER_GUEST = int(os.getenv("AI_TURNS_PER_GUEST") or "10")
AI_TURNS_TOTAL = int(os.getenv("AI_TURNS_TOTAL") or "70")  # a day, everyone together

# Optional: LangSmith records every agent step. LangGraph reads the same variables itself.
TRACING = _flag("LANGSMITH_TRACING", "false") and bool(os.getenv("LANGSMITH_API_KEY"))


def llm_enabled() -> bool:
    return bool(LLM_API_KEY)
