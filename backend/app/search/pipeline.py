"""How passages are ranked. Pure functions, used by both the app and the benchmark (evals/), so the
measured numbers describe the code that really runs.

    keyword ranking (BM25) --+
                             +-- fuse --> best passages --> cross-encoder re-ranks --> best pages
    meaning ranking (BGE)  --+
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.search.chunking import Chunk
from app.search.keyword import KeywordIndex
from app.search.tokenizer import query_terms

CANDIDATES = 50  # taken from each ranking
RRF_K = 10
MEANING_WEIGHT = 1.0
RERANK_TOP = 20  # passages the (slower) cross-encoder reads

# Limits from evals/calibrate.py. Below WEAK, 92% of questions asked of the wrong manual are caught,
# at the cost of doubting 4% of correct results.
STRONG, WEAK = 0.9, 0.1


@dataclass(frozen=True)
class PageHit:
    page: int
    position: int  # of the page's best passage
    confidence: float  # 0..1, from the cross-encoder

    @property
    def match(self) -> str:
        return "strong" if self.confidence >= STRONG else "weak" if self.confidence < WEAK else "possible"


def fuse(rankings: list[list[int]], weights: list[float], k: int = RRF_K) -> list[int]:
    """Weighted Reciprocal Rank Fusion: combine by position, so scores on different scales never mix."""
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, i in enumerate(ranking, 1):
            scores[i] = scores.get(i, 0.0) + weight / (k + rank)
    return sorted(scores, key=lambda i: (-scores[i], i))


def candidates(query: str, keyword: KeywordIndex, meaning_order: list[int]) -> list[int]:
    stems = [stem for _, stem in query_terms(query, natural_language=True)]
    return fuse([keyword.search(stems, CANDIDATES), meaning_order[:CANDIDATES]], [1.0, MEANING_WEIGHT])


def rank_pages(query: str, chunks: list[Chunk], order: list[int], score, limit: int) -> list[PageHit]:
    """`score(query, texts)` is the cross-encoder. A page counts as good as its best passage."""
    top = order[:RERANK_TOP]
    scores = dict(zip(top, score(query, [chunks[i].search_text for i in top])))
    by_score = sorted(top, key=lambda i: -scores[i])
    best: dict[int, PageHit] = {}
    for i in by_score:
        page = chunks[i].page
        if page not in best:
            best[page] = PageHit(page, i, round(1 / (1 + math.exp(-scores[i])), 4))
    return list(best.values())[:limit]
