"""Human-readable evidence for each result: match quality, best snippet and a reason sentence."""

from __future__ import annotations

from app.search.tokenizer import sentences, tokenize

FIELD_LABELS = {"name": "title", "category": "category", "description": "description", "content": "content"}


def match_quality(coverage: float | None, semantic_score: float | None) -> str:
    if coverage is not None and coverage > 0:
        if coverage >= 0.99:
            return "strong"
        return "partial" if coverage >= 0.5 else "weak"
    if semantic_score is not None:
        if semantic_score >= 0.55:
            return "strong"
        return "partial" if semantic_score >= 0.40 else "weak"
    return "weak"


def best_snippet(doc: dict, stems: list[str], semantic_chunk: str | None, max_len: int = 260) -> str:
    """The content sentence containing the most query terms; else the best semantic chunk; else the description."""
    best, best_hits = "", 0
    wanted = set(stems)
    for sent in sentences(doc["content"]):
        hits = len(wanted & set(tokenize(sent)))
        if hits > best_hits:
            best, best_hits = sent, hits
    text = best or semantic_chunk or doc["description"]
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def reason(
    display_terms: list[str],
    matched_display: list[str],
    field_matches: dict[str, list[str]],
    keyword_rank: int | None,
    semantic_rank: int | None,
    semantic_score: float | None,
    reranked: bool,
) -> str:
    parts = []
    if matched_display:
        quoted = ", ".join(f"'{t}'" for t in matched_display)
        if len(matched_display) == len(display_terms):
            parts.append(f"Matched all query terms ({quoted})")
        else:
            parts.append(f"Matched {len(matched_display)} of {len(display_terms)} query terms ({quoted})")
        fields = [FIELD_LABELS[f] for f in ("name", "category", "description", "content") if f in field_matches]
        if fields:
            parts[-1] += " in the " + ", ".join(fields)
        parts[-1] += "."
    if keyword_rank and semantic_rank:
        parts.append(f"Ranked #{keyword_rank} by keywords and #{semantic_rank} by meaning (similarity {semantic_score:.2f}).")
    elif semantic_rank and not matched_display:
        parts.append(f"No exact keyword match, but the text is semantically similar to the query (similarity {semantic_score:.2f}).")
    elif keyword_rank:
        parts.append(f"Ranked #{keyword_rank} by keyword relevance (BM25).")
    if reranked:
        parts.append("Order refined by a cross-encoder re-ranker.")
    return " ".join(parts) or "Relevant to the query."
