"""The "after" number: score the app's current search on a PM209 split and compare it with the original.

    python -m evals.run_techfix DATA_DIR RESULTS_DIR test [part/parts]

Calls the same functions as the API. The only difference is that vectors are compared in memory instead
of in Postgres; both are exact, so the order is the same (tests/test_search.py checks this).
With part/parts (for example 1/2) only some of the manuals are scored, and the last part to finish
prints the totals.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from app.search import models, pipeline
from evals.metrics import bootstrap_gain, load_pages, save, summary
from evals.tune import all_questions, build, meaning_order


def main() -> None:
    data, results, split = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    part, parts = map(int, (sys.argv[4] if len(sys.argv) > 4 else "1/1").split("/"))
    manuals = load_pages(data / f"{split}.jsonl")
    total = len(all_questions(manuals))
    manuals = {m: p for i, (m, p) in enumerate(manuals.items()) if i % parts == part - 1}
    index = build(data, manuals)

    ranks: dict[str, int | None] = {}
    before_rerank: dict[str, int | None] = {}
    seconds = []
    for m, page, q in all_questions(manuals):
        chunks, keyword, vectors = index[m]
        started = time.perf_counter()
        order = pipeline.candidates(q["question"], keyword, meaning_order(vectors, models.embed_query(q["question"])))
        hits = pipeline.rank_pages(q["question"], chunks, order, models.rerank_scores, 10)
        seconds.append(time.perf_counter() - started)
        for store, found in ((ranks, [h.page for h in hits]), (before_rerank, list(dict.fromkeys(chunks[i].page for i in order))[:10])):
            store[q["id"]] = found.index(page) + 1 if page in found else None
    (results / f"part_{split}_{part}of{parts}.json").write_text(json.dumps([ranks, before_rerank, seconds]), encoding="utf-8")

    pieces = [results / f"part_{split}_{i}of{parts}.json" for i in range(1, parts + 1)]
    if not all(p.exists() for p in pieces):
        return
    ranks, before_rerank, seconds = {}, {}, []
    for p in pieces:
        a, b, s = json.loads(p.read_text(encoding="utf-8"))
        ranks |= a
        before_rerank |= b
        seconds += s
    if len(ranks) != total:
        return
    for p in pieces:
        p.unlink()

    seconds.sort()
    save(results / f"techfix_{split}.json", "techfix", ranks, median_ms=round(seconds[len(seconds) // 2] * 1000))
    original = json.loads((results / f"original_hybrid_{split}.json").read_text(encoding="utf-8"))["ranks"]
    assert original.keys() == ranks.keys()
    print(f"{split}: {total} questions")
    for name, r in (("original", original), ("techfix, no re-ranking", before_rerank), ("techfix", ranks)):
        print(f"  {name:24} {summary(r)}")
    for k in (1, 3, 5):
        gain, low, high = bootstrap_gain(original, ranks, k)
        print(f"  gain in recall@{k}: {gain * 100:+.1f} points (95% interval {low * 100:+.1f} to {high * 100:+.1f})")
    print(f"  median search time {seconds[len(seconds) // 2] * 1000:.0f} ms")


if __name__ == "__main__":
    main()
