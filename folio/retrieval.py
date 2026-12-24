"""Passage ranking, document-level metrics and revision-aware caches."""

import math
import re
import time
from collections import Counter
from threading import Lock
from typing import Literal, get_args

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from .storage import Store

Strategy = Literal["Hybrid", "BM25", "TF-IDF"]
STRATEGIES = get_args(Strategy)


def tokens(text):
    return [w for w in re.findall(r"\w+", text.lower()) if w not in ENGLISH_STOP_WORDS]


def passages(docs):
    for doc in docs:
        words = doc["body"].split()
        for pos in range(0, len(words), 150):
            yield {
                "id": doc["id"],
                "name": doc["name"],
                "text": " ".join(words[pos : pos + 180]),
                "chunk": pos // 150 + 1,
            }
            if pos + 180 >= len(words):
                break


class Index:
    def __init__(self, docs):
        self.documents = [
            {"id": d["id"], "name": d["name"], "sample": d["sample"], "chars": len(d["body"])}
            for d in docs
        ]
        self.parts = list(passages(docs))
        self.tf = [Counter(tokens(p["text"])) for p in self.parts]
        df = Counter(w for c in self.tf for w in c)
        self.idf = {w: math.log((len(self.tf) + 1) / (n + 0.5)) for w, n in df.items()}
        self.lengths = [c.total() for c in self.tf]
        self.avg = sum(self.lengths) / max(1, len(self.tf)) or 1
        self.vec = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
            max_features=100_000,
        )
        if self.parts:
            self.mat = self.vec.fit_transform(" ".join(c) or "empty" for c in self.tf)

    def search(self, q: str, mode: Strategy):
        terms = sorted(set(tokens(q)))
        if not terms or not self.parts:
            return []
        scores = Counter()

        def add(values):
            ranked = sorted(range(len(values)), key=lambda i: -values[i])
            for rank, i in enumerate(ranked, 1):
                if values[i] <= 0:
                    break
                scores[i] += 1 / (10 + rank) if mode == "Hybrid" else values[i]

        if mode != "TF-IDF":
            values = []
            for c, length in zip(self.tf, self.lengths, strict=True):
                norm = 1.5 * (0.25 + 0.75 * length / self.avg)
                values.append(
                    sum(self.idf[w] * c[w] * 2.5 / (c[w] + norm) for w in terms if w in c)
                )
            add(values)
        if mode != "BM25":
            query = self.vec.transform([" ".join(terms)])
            values = (self.mat @ query.T).toarray().ravel()
            add([v if v >= 0.08 else 0 for v in values])
        seen = set()
        result = []
        for i, _ in scores.most_common():
            p = self.parts[i]
            if p["id"] not in seen:
                result.append(p)
                seen.add(p["id"])
        return result


def evaluate(index, cases):
    results = []
    if not cases:
        return results
    for mode in STRATEGIES:
        ranks = {}
        start = time.perf_counter()
        for case in cases:
            ids = [p["id"] for p in index.search(case["q"], mode)]
            ranks[case["id"]] = ids.index(case["target"]) + 1 if case["target"] in ids else 0
        ms = (time.perf_counter() - start) * 1000 / len(cases)
        n = len(cases)
        results.append(
            {
                "strategy": mode,
                "recall_1": sum(r == 1 for r in ranks.values()) / n,
                "recall_3": sum(0 < r <= 3 for r in ranks.values()) / n,
                "mrr": sum(1 / r for r in ranks.values() if r) / n,
                "latency_ms": ms,
                "ranks": ranks,
            }
        )
    return results


class SearchService:
    def __init__(self, store: Store):
        self.store = store
        self.index_revision = None
        self.eval_revision = None
        self._lock = Lock()
        self._eval_lock = Lock()

    def snapshot(self):
        # Fetch documents and labels in one read transaction. Build outside SQLite.
        with self._lock:
            with self.store.connection() as db:
                revision = tuple(db.execute("SELECT docs,labels FROM revisions").fetchone())
                cases = self.store.labels(db)
                if self.index_revision != revision[0]:
                    docs = db.execute("SELECT id,name,body,sample FROM docs ORDER BY id").fetchall()
            if self.index_revision != revision[0]:
                self.index = Index(docs)
                self.index_revision = revision[0]
            return self.index, cases, revision

    def benchmark(self, refresh=False, report=False):
        with self._eval_lock:
            index, cases, revision = self.snapshot()
            if refresh or revision != self.eval_revision:
                self.results = evaluate(index, cases)
                self.eval_revision = revision
            if report:
                return {"documents": index.documents, "cases": cases, "results": self.results}
            return self.results
