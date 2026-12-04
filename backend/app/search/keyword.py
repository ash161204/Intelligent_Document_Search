"""Field-weighted BM25 over an inverted index.

score(d, q) = sum over fields f of  w_f * sum over terms t of  IDF(t) * tf*(k1+1) / (tf + k1*(1 - b + b*len_f(d)/avg_len_f))
IDF(t)      = ln((N - df + 0.5) / (df + 0.5) + 1)        (df counted at document level)
Only documents that contain at least one query term are scored (candidates from the postings).
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from app import config
from app.search.tokenizer import tokenize

FIELDS = ("name", "category", "description", "content")


@dataclass
class KeywordHit:
    doc_id: int
    score: float
    matched: list[str]  # stems, query order
    field_matches: dict[str, list[str]] = field(default_factory=dict)


class KeywordIndex:
    def __init__(self) -> None:
        self.build([])

    def build(self, docs: list[dict]) -> None:
        self.n_docs = len(docs)
        self.tf: dict[str, dict[int, Counter]] = {f: {} for f in FIELDS}
        self.lengths: dict[str, dict[int, int]] = {f: {} for f in FIELDS}
        self.df: Counter = Counter()
        self.postings: dict[str, set[int]] = defaultdict(set)
        for doc in docs:
            seen: set[str] = set()
            for f in FIELDS:
                tokens = tokenize(doc[f])
                counts = Counter(tokens)
                self.tf[f][doc["id"]] = counts
                self.lengths[f][doc["id"]] = len(tokens)
                seen.update(counts)
            for term in seen:
                self.df[term] += 1
                self.postings[term].add(doc["id"])
        self.avg_len = {f: (sum(self.lengths[f].values()) / self.n_docs if self.n_docs else 0.0) for f in FIELDS}

    def idf(self, term: str) -> float:
        df = self.df.get(term, 0)
        return math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1)

    def search(self, terms: list[str]) -> list[KeywordHit]:
        terms = list(dict.fromkeys(terms))
        if not terms:
            return []
        candidates = set().union(*(self.postings.get(t, set()) for t in terms))
        k1, b = config.BM25_K1, config.BM25_B
        idfs = {t: self.idf(t) for t in terms}
        hits = []
        for doc_id in candidates:
            score, matched, fields = 0.0, set(), {}
            for f in FIELDS:
                avg = self.avg_len[f] or 1.0
                norm = 1 - b + b * self.lengths[f][doc_id] / avg
                counts = self.tf[f][doc_id]
                for t in terms:
                    tf = counts.get(t, 0)
                    if tf:
                        score += config.FIELD_WEIGHTS[f] * idfs[t] * tf * (k1 + 1) / (tf + k1 * norm)
                        matched.add(t)
                        fields.setdefault(f, []).append(t)
            if score > 0:
                hits.append(KeywordHit(doc_id, score, [t for t in terms if t in matched], fields))
        hits.sort(key=lambda h: (-h.score, h.doc_id))
        return hits
