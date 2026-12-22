"""The "before" number: score the ORIGINAL search code (git commit 2a85e19) on PM209.

    git archive 2a85e19 backend | tar -x -C ORIGINAL_DIR
    python evals/run_original.py ORIGINAL_DIR/backend DATA_DIR RESULTS_DIR val test

The original code is imported unmodified and needs its own requirements (PyTorch). It searches
documents, so every manual page is given to it as one document.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
original, data, results = (Path(a).resolve() for a in sys.argv[1:4])
sys.path[:0] = [str(original), str(HERE)]

import metrics  # noqa: E402
from app.schemas import SearchMode  # noqa: E402
from app.search.engine import engine  # noqa: E402
from app.services.search import retrieve  # noqa: E402

assert Path(sys.modules["app"].__file__).is_relative_to(original), "imported the wrong app package"


def main() -> None:
    assert engine.semantic.load(), engine.semantic.error
    for split in sys.argv[4:]:
        ranks = {mode: {} for mode in SearchMode}
        started = time.perf_counter()
        for pages in metrics.load_pages(data / f"{split}.jsonl").values():
            docs = []
            for p in pages:
                text = " ".join(line for line, _ in p["lines"])
                docs.append({"id": p["page"], "name": f"Page {p['page']}", "category": "manual", "description": text[:160], "content": text})
            engine.docs = {d["id"]: d for d in docs}
            engine.keyword.build(docs)
            engine.version += 1  # makes the engine re-embed on the next search
            for p in pages:
                for q in p["questions"]:
                    for mode in SearchMode:
                        found = [r.id for r in retrieve(q["question"], q["question"], mode, 10, natural_language=True)[0]]
                        ranks[mode][q["id"]] = found.index(p["page"]) + 1 if p["page"] in found else None
        for mode in SearchMode:
            metrics.save(results / f"original_{mode.value}_{split}.json", f"original {mode.value}", ranks[mode])
            print(f"{split:5} original {mode.value:9} n={len(ranks[mode])} {metrics.summary(ranks[mode])}", flush=True)
        print(f"      {time.perf_counter() - started:.0f}s", flush=True)


if __name__ == "__main__":
    main()
