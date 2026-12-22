"""Choose the confidence limits behind "Strong match" and "This manual may not cover that".

    python -m evals.calibrate DATA_DIR

Asks validation questions twice: of the right manual, and of a manual from another product family
(where there is normally no answer). Prints how often each limit would be right or wrong.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

from app.search import models, pipeline
from evals.metrics import load_pages
from evals.tune import all_questions, build, embed_questions, meaning_order


def main() -> None:
    data = Path(sys.argv[1])
    manuals = load_pages(data / "val.jsonl")
    index = build(data, manuals)
    rng = random.Random(5)
    questions = rng.sample(all_questions(manuals), 200)
    vectors = embed_questions(data, questions)

    def top(manual: str, question: str, vector) -> pipeline.PageHit:
        chunks, keyword, emb = index[manual]
        return pipeline.rank_pages(question, chunks, pipeline.candidates(question, keyword, meaning_order(emb, vector)), models.rerank_scores, 1)[0]

    right_page, wrong_page, no_answer = [], [], []
    for (m, page, q), v in zip(questions, vectors):
        hit = top(m, q["question"], v)
        (right_page if hit.page == page else wrong_page).append(hit.confidence)
        others = [o for o in manuals if o.split("_")[0].lower() != m.split("_")[0].lower()]
        no_answer.append(top(rng.choice(others), q["question"], v).confidence)

    print(f"first result: right page {len(right_page)}, another page {len(wrong_page)}; wrong manual {len(no_answer)}")
    print("limit   right page above   other page above   wrong manual above")
    for limit in (0.01, 0.03, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 0.95, 0.98, 0.99):
        shares = [sum(c >= limit for c in group) / len(group) for group in (right_page, wrong_page, no_answer)]
        print(f"{limit:5}   {shares[0]:16.0%}   {shares[1]:16.0%}   {shares[2]:18.0%}")


if __name__ == "__main__":
    main()
