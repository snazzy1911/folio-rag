"""Reproduce the demo benchmark without opening a workspace or calling an LLM."""

import json

from .retrieval import Index, evaluate
from .storage import Store


def run():
    demo = Store.demo_data()
    docs = [
        {"sample": 1, "id": i, "name": name, "body": body}
        for i, (name, body) in enumerate(demo["documents"], 1)
    ]
    cases = [{"id": i, "q": q, "target": target} for i, (q, target) in enumerate(demo["cases"], 1)]
    return evaluate(Index(docs), cases)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
