"""Text preprocessing shared by indexing and querying:
lowercase -> strip punctuation -> split -> drop stopwords -> Porter stem.
The SAME pipeline must be applied to documents and queries, or terms won't line up."""

from __future__ import annotations

import re
import string
from functools import lru_cache

from nltk.stem import PorterStemmer

from app import config

# Apostrophes are removed, not replaced by a space: "won't" must not become "won" and "t".
_PUNCT = str.maketrans({c: " " for c in string.punctuation + "\u2013\u2014\u2022\u201c\u201d\u2026"} | {"'": "", "\u2019": "", "\u2018": ""})
_stemmer = PorterStemmer()

# Extra words that carry no search meaning in natural-language questions.
QUESTION_WORDS = frozenset(
    "where find information info about tell show give need want looking look know explain please get learn "
    "does do how what which who whom why when can could would should us me document documents doc docs "
    "anything something related regarding guide guidance details detail".split()
)


def clean(text: str) -> str:
    return text.lower().translate(_PUNCT)


@lru_cache(maxsize=1)
def stopwords() -> frozenset[str]:
    if not config.STOPWORDS_FILE.exists():
        return frozenset()
    words = config.STOPWORDS_FILE.read_text(encoding="utf-8").split()
    return frozenset(w for word in words for w in clean(word).split())


@lru_cache(maxsize=50_000)
def stem(word: str) -> str:
    return _stemmer.stem(word)


def words(text: str, drop_question_words: bool = False) -> list[str]:
    """Normalised words with stopwords removed (not stemmed) - used for display."""
    sw = stopwords()
    out = [w for w in clean(text).split() if w not in sw]
    if drop_question_words:
        out = [w for w in out if w not in QUESTION_WORDS]
    return out


def tokenize(text: str) -> list[str]:
    return [stem(w) for w in words(text)]


def query_terms(text: str, natural_language: bool = False) -> list[tuple[str, str]]:
    """[(display_word, stem), ...] without duplicates, in query order."""
    seen, out = set(), []
    for w in words(text, drop_question_words=natural_language):
        s = stem(w)
        if s not in seen:
            seen.add(s)
            out.append((w, s))
    return out


SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    return [s.strip() for s in SENTENCE_SPLIT.split(text) if s.strip()]
