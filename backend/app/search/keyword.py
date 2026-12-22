"""BM25 keyword ranking over the passages of one manual.

score(d, q) = sum over query terms t of  IDF(t) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / avg_len))
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from app.search.tokenizer import tokenize


class KeywordIndex:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.lengths: list[int] = []
        for i, text in enumerate(texts):
            tokens = tokenize(text)
            self.lengths.append(len(tokens))
            for term, tf in Counter(tokens).items():
                self.postings[term].append((i, tf))
        self.avg_len = (sum(self.lengths) / len(self.lengths) if self.lengths else 0.0) or 1.0

    def search(self, terms: list[str], limit: int) -> list[int]:
        """Positions of the best passages, best first. `terms` are stems from the tokenizer."""
        n = len(self.lengths)
        scores: dict[int, float] = defaultdict(float)
        for term in dict.fromkeys(terms):
            hits = self.postings.get(term, ())
            idf = math.log((n - len(hits) + 0.5) / (len(hits) + 0.5) + 1)
            for i, tf in hits:
                norm = 1 - self.b + self.b * self.lengths[i] / self.avg_len
                scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
        return sorted(scores, key=lambda i: (-scores[i], i))[:limit]
