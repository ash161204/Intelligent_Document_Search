"""Search orchestration: validate -> understand -> retrieve -> fuse -> (re-rank) -> explain."""

from __future__ import annotations

import logging
import math
import sqlite3
import time

from app import config
from app.errors import InvalidQuery
from app.schemas import InterpretedQuery, QueryRequest, QueryResponse, SearchMode, SearchResponse, SearchResult
from app.search import explain, llm
from app.search.engine import engine
from app.search.hybrid import FusedHit, rrf_fuse
from app.search.tokenizer import query_terms

logger = logging.getLogger(__name__)


def validate_query(q: str | None) -> str:
    if q is None or not q.strip():
        raise InvalidQuery("Query must not be empty.")
    q = " ".join(q.split())
    if len(q) < config.MIN_QUERY_LENGTH:
        raise InvalidQuery(f"Query is too short; use at least {config.MIN_QUERY_LENGTH} characters.")
    if len(q) > config.MAX_QUERY_LENGTH:
        raise InvalidQuery(f"Query is too long; use at most {config.MAX_QUERY_LENGTH} characters.")
    return q


def _short(text: str, n: int = config.SHORT_DESCRIPTION_LENGTH) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def retrieve(
    terms_text: str,
    semantic_text: str,
    mode: SearchMode,
    limit: int,
    natural_language: bool = False,
    category: str | None = None,
    rerank: bool = False,
) -> tuple[list[SearchResult], SearchMode, list[str], list[str], str | None]:
    """Returns (results, effective_mode, display_terms, notes, message)."""
    terms = query_terms(terms_text, natural_language=natural_language)
    display = [w for w, _ in terms]
    stems = [s for _, s in terms]
    display_of = {s: w for w, s in terms}
    notes: list[str] = []

    if not stems:
        return [], mode, display, notes, (
            "Your query only contains very common words. Try specific keywords, e.g. 'expense reimbursement'."
        )

    keyword_hits = engine.keyword.search(stems) if mode in (SearchMode.keyword, SearchMode.hybrid) else []
    semantic_hits = []
    if mode in (SearchMode.semantic, SearchMode.hybrid):
        hits = engine.semantic_hits(semantic_text)
        if hits is None:
            notes.append("Semantic search is unavailable right now, so results use keyword ranking only.")
            if mode == SearchMode.semantic:
                keyword_hits = engine.keyword.search(stems)
            mode = SearchMode.keyword
        else:
            semantic_hits = [h for h in hits if h.score >= config.SEMANTIC_MIN_SCORE]

    # "No meaningful result" guard: a document matching only a small part of a multi-word query
    # (e.g. 1 of 4 words) is noise unless the embedding model also finds it relevant.
    if len(stems) > 1:
        semantic_ids = {h.doc_id for h in semantic_hits}
        keyword_hits = [h for h in keyword_hits
                        if len(h.matched) / len(stems) >= config.MIN_TERM_COVERAGE or h.doc_id in semantic_ids]

    if category:
        allowed = {d_id for d_id, d in engine.docs.items() if d["category"].lower() == category.lower()}
        keyword_hits = [h for h in keyword_hits if h.doc_id in allowed]
        semantic_hits = [h for h in semantic_hits if h.doc_id in allowed]

    if mode == SearchMode.keyword:
        fused = [FusedHit(h.doc_id, h.score, keyword=h, keyword_rank=i) for i, h in enumerate(keyword_hits, 1)]
    elif mode == SearchMode.semantic:
        fused = [FusedHit(h.doc_id, h.score, semantic=h, semantic_rank=i) for i, h in enumerate(semantic_hits, 1)]
    else:
        fused = rrf_fuse(keyword_hits, semantic_hits, config.RRF_K)

    rerank_scores: dict[int, float] = {}
    if rerank and fused:
        pool = fused[: config.RERANK_CANDIDATES]
        passages = [f"{engine.docs[f.doc_id]['name']}. {engine.docs[f.doc_id]['description']} "
                    f"{engine.docs[f.doc_id]['content'][:1500]}" for f in pool]
        scores = engine.reranker.scores(semantic_text, passages)
        if scores is None:
            notes.append("The re-ranker is unavailable, so the original order is kept.")
        else:
            rerank_scores = {f.doc_id: s for f, s in zip(pool, scores)}
            fused = sorted(pool, key=lambda f: -rerank_scores[f.doc_id]) + fused[len(pool):]

    fused = fused[:limit]
    if not fused:
        return [], mode, display, notes, f"No documents matched '{terms_text}'. Try different or more general keywords."

    top = fused[0].score or 1.0
    results = []
    for f in fused:
        doc = engine.docs[f.doc_id]
        matched = [display_of[s] for s in (f.keyword.matched if f.keyword else [])]
        fields = {k: [display_of[s] for s in v] for k, v in (f.keyword.field_matches if f.keyword else {}).items()}
        coverage = len(matched) / len(stems) if f.keyword else None
        sem_score = f.semantic.score if f.semantic else None
        if rerank_scores:
            score = rerank_scores.get(f.doc_id, f.score)
            relevance = 1 / (1 + math.exp(-score))
        else:
            score, relevance = f.score, f.score / top
        results.append(SearchResult(
            id=doc["id"], name=doc["name"], category=doc["category"], description=_short(doc["description"]),
            score=round(score, 4), relevance=round(relevance, 3),
            match_quality=explain.match_quality(coverage, sem_score),
            matched_terms=matched, field_matches=fields,
            bm25_rank=f.keyword_rank, semantic_rank=f.semantic_rank,
            semantic_score=round(sem_score, 4) if sem_score is not None else None,
            rerank_score=round(rerank_scores[f.doc_id], 4) if f.doc_id in rerank_scores else None,
            snippet=explain.best_snippet(doc, f.keyword.matched if f.keyword else [], f.semantic.chunk if f.semantic else None),
            reason=explain.reason(display, matched, fields, f.keyword_rank, f.semantic_rank, sem_score,
                                  bool(rerank_scores)),
        ))
    return results, mode, display, notes, None


def search(conn: sqlite3.Connection, q: str | None, mode: SearchMode, limit: int, category: str | None) -> SearchResponse:
    query = validate_query(q)
    started = time.perf_counter()
    engine.ensure_fresh(conn)
    results, used_mode, _, notes, message = retrieve(query, query, mode, limit, category=category)
    logger.info("search q=%r mode=%s results=%d in %.0f ms", query, used_mode.value, len(results),
                (time.perf_counter() - started) * 1000)
    return SearchResponse(query=query, mode=used_mode, total=len(results), results=results, message=message, notes=notes)


def natural_language_query(conn: sqlite3.Connection, req: QueryRequest) -> QueryResponse:
    question = validate_query(req.query)
    started = time.perf_counter()
    engine.ensure_fresh(conn)
    notes: list[str] = []
    use_llm = config.llm_enabled() if req.use_llm is None else bool(req.use_llm)
    if use_llm and not config.llm_enabled():
        notes.append("LLM features need OPENROUTER_API_KEY; answered without them.")
        use_llm = False

    rewritten = llm.rewrite_query(question) if use_llm else None
    if use_llm and rewritten is None:
        notes.append("Query rewriting was skipped (the LLM didn't respond).")
    terms_text = f"{question} {rewritten}" if rewritten else question
    mode = SearchMode.hybrid if engine.semantic is not None else SearchMode.keyword

    results, used_mode, display, more_notes, message = retrieve(
        terms_text, rewritten or question, mode, req.limit, natural_language=True, category=req.category, rerank=req.rerank
    )
    notes += more_notes
    categories = {d["category"].lower(): d["category"] for d in engine.docs.values()}
    hint = next((categories[w] for w in display if w in categories), None)

    answer = None
    if use_llm and results:
        answer = llm.answer(question, [engine.docs[r.id] for r in results])
        if answer is None:
            notes.append("No AI answer this time (the LLM didn't respond); the ranked documents are still shown.")
    logger.info("query q=%r results=%d llm=%s in %.0f ms", question, len(results), use_llm,
                (time.perf_counter() - started) * 1000)
    return QueryResponse(
        query=question,
        interpreted_query=InterpretedQuery(keywords=display, rewritten_query=rewritten, category_hint=hint, mode=used_mode),
        total=len(results), results=results, answer=answer, message=message, notes=notes,
    )
