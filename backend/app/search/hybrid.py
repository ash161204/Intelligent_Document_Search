"""Reciprocal Rank Fusion: combine rankings by position, so BM25 (0..inf) and cosine (-1..1)
never have to be put on the same scale.   rrf(d) = sum over rankers of 1 / (k + rank_in_ranker(d))"""

from __future__ import annotations

from dataclasses import dataclass

from app.search.keyword import KeywordHit
from app.search.semantic import SemanticHit


@dataclass
class FusedHit:
    doc_id: int
    score: float
    keyword: KeywordHit | None = None
    keyword_rank: int | None = None
    semantic: SemanticHit | None = None
    semantic_rank: int | None = None


def rrf_fuse(keyword_hits: list[KeywordHit], semantic_hits: list[SemanticHit], k: int) -> list[FusedHit]:
    fused: dict[int, FusedHit] = {}
    for rank, hit in enumerate(keyword_hits, 1):
        fused.setdefault(hit.doc_id, FusedHit(hit.doc_id, 0.0))
        fused[hit.doc_id].keyword, fused[hit.doc_id].keyword_rank = hit, rank
    for rank, hit in enumerate(semantic_hits, 1):
        fused.setdefault(hit.doc_id, FusedHit(hit.doc_id, 0.0))
        fused[hit.doc_id].semantic, fused[hit.doc_id].semantic_rank = hit, rank
    for item in fused.values():
        item.score = sum(1 / (k + r) for r in (item.keyword_rank, item.semantic_rank) if r is not None)
    return sorted(fused.values(), key=lambda h: (-h.score, h.keyword_rank or 10**9, h.doc_id))
