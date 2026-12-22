"""Compare search settings on the PM209 VALIDATION split (never the test split).

    python -m evals.tune DATA_DIR first    # chunk sizes and fusion, before re-ranking
    python -m evals.tune DATA_DIR rerank   # re-ranking, with the app's current settings

Uses the app's own chunker, keyword index and models. Vectors and re-ranker scores are cached in
DATA_DIR/cache, so trying another combination takes seconds.
"""

from __future__ import annotations

import hashlib
import inspect
import itertools
import random
import sys
import time
from pathlib import Path

import numpy as np

from app.search import models, pipeline
from app.search.chunking import Line, build_chunks
from app.search.keyword import KeywordIndex
from app.search.tokenizer import query_terms
from evals.metrics import load_pages, summary


def cached(path: Path, make):
    if path.exists():
        return np.load(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    value = make()
    np.save(path, value)
    return value


def key(*parts) -> str:
    return hashlib.sha1("\x1f".join(map(str, parts)).encode()).hexdigest()[:16]


def build(data: Path, manuals: dict, **options) -> dict:
    """{manual: (chunks, keyword index, vectors)}"""
    index = {}
    for m, pages in manuals.items():
        chunks = build_chunks([(p["page"], [Line(*x) for x in p["lines"]]) for p in pages], **options)
        texts = [c.search_text for c in chunks]
        index[m] = (chunks, KeywordIndex(texts), cached(data / "cache" / f"p_{key(m, *texts)}.npy", lambda: models.embed_passages(texts)))
    return index


def embed_questions(data: Path, questions: list) -> np.ndarray:
    texts = [q["question"] for _, _, q in questions]
    return cached(data / "cache" / f"q_{key(*texts)}.npy", lambda: np.stack([models.embed_query(t) for t in texts]))


def all_questions(manuals: dict) -> list[tuple[str, int, dict]]:
    return [(m, p["page"], q) for m, pages in manuals.items() for p in pages for q in p["questions"]]


def meaning_order(vectors: np.ndarray, query: np.ndarray) -> list[int]:
    return [int(i) for i in np.argsort(-(vectors @ query), kind="stable")[: pipeline.CANDIDATES]]


def report(name: str, runs: list, pages_of) -> dict:
    """runs: (question, correct page, ...); pages_of(run) -> ranked page numbers"""
    ranks = {}
    for run in runs:
        found = list(dict.fromkeys(pages_of(run)))[:10]
        ranks[run[0]["id"]] = found.index(run[1]) + 1 if run[1] in found else None
    print(f"  {name:40} {summary(ranks)}", flush=True)
    return ranks


def first_stage(data: Path, manuals: dict) -> None:
    questions = all_questions(manuals)
    vectors = embed_questions(data, questions)
    for size, overlap in ((50, 10), (80, 20), (120, 30)):
        started = time.perf_counter()
        index = build(data, manuals, max_words=size, overlap_words=overlap)
        print(f"\nup to {size} words, overlap {overlap}: {sum(len(v[0]) for v in index.values())} passages ({time.perf_counter() - started:.0f}s)", flush=True)
        runs = []
        for (m, page, q), v in zip(questions, vectors):
            chunks, keyword, emb = index[m]
            stems = [s for _, s in query_terms(q["question"], natural_language=True)]
            runs.append((q, page, chunks, keyword.search(stems, pipeline.CANDIDATES), meaning_order(emb, v)))
        report("keyword", runs, lambda r: [r[2][i].page for i in r[3]])
        report("meaning", runs, lambda r: [r[2][i].page for i in r[4]])
        for w, k in itertools.product((1.0, 1.5, 2.5), (10, 60)):
            report(f"fused, meaning x{w}, k={k}", runs, lambda r: [r[2][i].page for i in pipeline.fuse([r[3], r[4]], [1.0, w], k)])


def rerank(data: Path, manuals: dict, sample: int = 500, depth: int = 20) -> None:
    questions = random.Random(11).sample(all_questions(manuals), sample)
    vectors = embed_questions(data, questions)
    index = build(data, manuals)
    runs, texts = [], []
    for (m, page, q), v in zip(questions, vectors):
        chunks, keyword, emb = index[m]
        order = pipeline.candidates(q["question"], keyword, meaning_order(emb, v))[:depth]
        runs.append((q, page, chunks, order))
        texts.append([chunks[i].search_text for i in order])

    def score_all() -> np.ndarray:
        started, out = time.perf_counter(), np.full((len(runs), depth), -1e9)
        for row, run, t in zip(out, runs, texts):
            row[: len(t)] = models.rerank_scores(run[0]["question"], t)
        print(f"scored {sum(map(len, texts))} pairs in {time.perf_counter() - started:.0f}s", flush=True)
        return out

    scores = cached(data / "cache" / f"r_{key(models.config.RERANK_MODEL, inspect.getsource(models.rerank_scores), *itertools.chain(*texts))}.npy", score_all)
    runs = [(*r, s) for r, s in zip(runs, scores)]
    print(f"{sample} questions")
    report("before re-ranking", runs, lambda r: [r[2][i].page for i in r[3]])
    for top in (10, 20):
        def by_rerank(r):
            order = r[3][:top]
            return [order[j] for j in np.argsort(-r[4][: len(order)], kind="stable")]

        report(f"re-rank top {top}", runs, lambda r: [r[2][i].page for i in by_rerank(r)])
        for w in (0.5, 1.0, 2.0):
            report(f"re-rank top {top}, fused x{w}", runs, lambda r: [r[2][i].page for i in pipeline.fuse([r[3][:top], by_rerank(r)], [1.0, w])])


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    {"first": first_stage, "rerank": rerank}[sys.argv[2]](folder, load_pages(folder / "val.jsonl"))
