"""Page-retrieval metrics. Each PM209 question has exactly one correct page, so Recall@K = "was it in the top K?"."""

from __future__ import annotations

import json
import random
from pathlib import Path

KS = (1, 3, 5)


def load_pages(path: Path) -> dict[str, list[dict]]:
    """{manual: [page, ...]}"""
    manuals: dict[str, list[dict]] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            page = json.loads(line)
            manuals.setdefault(page["manual"], []).append(page)
    return manuals


def summary(ranks: dict[str, int | None]) -> dict[str, float]:
    """ranks: question id -> position of the correct page (1 = first), or None if it wasn't returned."""
    n = len(ranks)
    out = {f"recall@{k}": sum(1 for r in ranks.values() if r and r <= k) / n for k in KS}
    out["mrr@10"] = sum(1 / r for r in ranks.values() if r and r <= 10) / n
    return {k: round(v, 4) for k, v in out.items()}


def bootstrap_gain(before: dict, after: dict, k: int = 5, rounds: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """Gain in Recall@K with a 95% interval. Whole manuals are resampled, because questions about one manual aren't independent."""
    by_manual: dict[str, list[int]] = {}
    for qid, a in after.items():
        b = before[qid]
        by_manual.setdefault(qid.rpartition("_")[0], []).append(int(bool(a and a <= k)) - int(bool(b and b <= k)))
    groups = [(sum(v), len(v)) for v in by_manual.values()]
    rng = random.Random(seed)
    gains = []
    for _ in range(rounds):
        sample = rng.choices(groups, k=len(groups))
        gains.append(sum(s for s, _ in sample) / sum(n for _, n in sample))
    gains.sort()
    mean = sum(s for s, _ in groups) / sum(n for _, n in groups)
    return mean, gains[int(0.025 * rounds)], gains[int(0.975 * rounds)]


def save(path: Path, name: str, ranks: dict, **extra) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": name, "questions": len(ranks), "metrics": summary(ranks), **extra, "ranks": ranks}), encoding="utf-8")
