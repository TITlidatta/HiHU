"""Measure search quality on a list of questions with known answers.

dataset: [{"query": "beacon pilot budget", "expected": "client/beacon/beacon-pilot-plan.md"}, ...]
hit@k = share of questions whose expected file is in the top k results
MRR   = average of 1/rank of the expected file (0 if missing)
"""

import json
from pathlib import Path


def evaluate(retriever, dataset: list[dict], k: int = 5) -> dict:
    hits, reciprocal, details = 0, 0.0, []
    for case in dataset:
        paths = [r["path"] for r in retriever.search(case["query"], k=k)]
        rank = next((i for i, p in enumerate(paths, start=1) if p.endswith(case["expected"])), None)
        hits += rank is not None
        reciprocal += 1 / rank if rank else 0.0
        details.append({"query": case["query"], "expected": case["expected"], "rank": rank})
    n = max(len(dataset), 1)
    return {"cases": len(dataset), "k": k, "hit_at_k": round(hits / n, 3), "mrr": round(reciprocal / n, 3),
            "details": details}


def load_dataset(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))
