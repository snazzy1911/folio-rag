import sqlite3
from contextlib import closing

import pytest

from folio.benchmark import run
from folio.retrieval import Index, SearchService, evaluate
from folio.storage import Store


def test_demo_scores():
    results = run()
    expected = {
        "Hybrid": (9 / 12, 1, 0.875),
        "BM25": (9 / 12, 11 / 12, 10 / 12),
        "TF-IDF": (11 / 12, 1, 11.5 / 12),
    }
    for r in results:
        assert (r["recall_1"], r["recall_3"], r["mrr"]) == pytest.approx(expected[r["strategy"]])
        assert r["latency_ms"] >= 0


def test_ranking_and_misses():
    idx = Index(
        [
            {"sample": 0, "id": 1, "name": "a", "body": "falcon " * 400},
            {"sample": 0, "id": 2, "name": "b", "body": "falcon owl"},
        ]
    )
    assert len(idx.parts) == 4
    assert len(idx.search("falcon", "Hybrid")) == 2
    assert idx.search("the", "TF-IDF") == []
    for result in evaluate(
        idx, [{"q": "owl", "target": 2, "id": 1}, {"q": "zzz", "target": 1, "id": 2}]
    ):
        assert result["ranks"] == {1: 1, 2: 0}
        assert result["mrr"] == 0.5


def test_cache_invalidation_across_instances(tmp_path):
    store = Store(tmp_path / "docs.db", demo=False)
    store.initialize()
    other = Store(store.path, demo=False)
    search = SearchService(store)
    first = search.snapshot()[0]
    doc_id = other.add("file.txt", "Peregrine")
    second = search.snapshot()[0]
    assert second is not first
    assert search.benchmark() == []
    other.label("Peregrine", doc_id)
    assert search.snapshot()[0] is second
    results = search.benchmark()
    assert results[0]["mrr"] == 1
    assert search.benchmark() is results
    assert search.benchmark(refresh=True) is not results
    other.unlabel(1)
    assert search.benchmark() == []


def test_upgrade_preserves_custom_docs(tmp_path):
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE docs(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,body TEXT)")
        db.execute("INSERT INTO docs(name,body) VALUES ('example.txt','Kestrel')")
    store = Store(path, demo=True)
    store.initialize()
    assert store.metadata()["documents"] == [
        {"id": 1, "name": "example.txt", "chars": 7, "sample": 0}
    ]
    store.remove(1)
    store.initialize()
    assert store.metadata()["documents"] == []
