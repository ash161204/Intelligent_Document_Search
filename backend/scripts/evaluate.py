"""Measure ranking quality on the labelled golden set: Precision@K, Recall@K, F1 and MRR per mode.

    python -m scripts.evaluate            (from backend/, K=3)
    python -m scripts.evaluate --k 5

Queries with no relevant documents count as correct when nothing is returned.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=3)
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp()) / "eval.db"
    os.environ["DB_PATH"] = str(tmp)
    from app import config
    from app.db import connect, init_db
    from app.schemas import SearchMode
    from app.search.engine import engine
    from app.seed import seed_if_empty
    from app.services.search import retrieve

    init_db()
    seed_if_empty()
    conn = connect()
    engine.ensure_fresh(conn)
    cases = json.loads((config.DATA_DIR / "golden_dataset.json").read_text(encoding="utf-8"))["test_cases"]

    modes = [SearchMode.keyword] + ([SearchMode.semantic, SearchMode.hybrid] if engine.semantic and engine.semantic.load() else [])
    print(f"{'mode':<9} {'P@' + str(args.k):>6} {'R@' + str(args.k):>6} {'F1':>6} {'MRR':>6}   no-result queries handled")
    for mode in modes:
        p_sum = r_sum = f_sum = mrr_sum = 0.0
        n_pos = empty_ok = n_empty = 0
        for case in cases:
            nl = "?" in case["query"] or case["query"].lower().startswith(("how", "where", "what"))
            results, *_ = retrieve(case["query"], case["query"], mode, args.k, natural_language=nl)
            got = [r.name for r in results]
            relevant = set(case["relevant"])
            if not relevant:
                n_empty += 1
                empty_ok += not got
                continue
            n_pos += 1
            hits = sum(1 for g in got if g in relevant)
            p, r = hits / args.k, hits / len(relevant)
            p_sum, r_sum = p_sum + p, r_sum + r
            f_sum += 2 * p * r / (p + r) if p + r else 0.0
            mrr_sum += next((1 / i for i, g in enumerate(got, 1) if g in relevant), 0.0)
        print(f"{mode.value:<9} {p_sum / n_pos:>6.3f} {r_sum / n_pos:>6.3f} {f_sum / n_pos:>6.3f} {mrr_sum / n_pos:>6.3f}"
              f"   {empty_ok}/{n_empty}")
    conn.close()


if __name__ == "__main__":
    main()
