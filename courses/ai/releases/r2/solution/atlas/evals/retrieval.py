# atlas/evals/retrieval.py: Days 23 and 29 (compact): labelled cases, recall@k, MRR. Stdlib, offline.
import json
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import mean
from typing import Literal

from atlas.config import DATA_DIR
from atlas.schemas import Hit


@dataclass(frozen=True)
class RetrievalCase:
    id: str
    query: str
    relevant: list[str]
    kind: str                   # "exact_term" | "semantic" | "multi_hop"


def load_retrieval_cases(split: Literal["dev", "test", "all"] = "test") -> list[RetrievalCase]:
    """Day 23's deterministic split: every other case within each kind. The gate uses `test`."""
    path = DATA_DIR / "eval" / "retrieval_queries.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = [RetrievalCase(r["id"], r["query"], list(r["relevant_doc_ids"]), r["kind"]) for r in rows]
    if split == "all":
        return cases
    by_kind: dict[str, list[RetrievalCase]] = defaultdict(list)
    for c in sorted(cases, key=lambda c: c.id):
        by_kind[c.kind].append(c)
    keep = 0 if split == "dev" else 1
    return [c for group in by_kind.values() for i, c in enumerate(group) if i % 2 == keep]


def ranked_doc_ids(hits: Sequence[Hit]) -> list[str]:
    return list(dict.fromkeys(h.chunk.doc_id for h in hits))     # Day 25: chunks -> pages, best first


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant)


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    return next((1 / pos for pos, doc in enumerate(ranked, start=1) if doc in relevant), 0.0)


def evaluate_retrieval(search_fn: Callable[[str], list[Hit]], cases: Sequence[RetrievalCase],
                       *, k: int = 5) -> dict:
    """Day 29's harness, compact: one row per case plus the two headline numbers."""
    rows = []
    for c in cases:
        ranked, relevant = ranked_doc_ids(search_fn(c.query)), set(c.relevant)
        rows.append({"id": c.id, "kind": c.kind, "recall": recall_at_k(ranked, relevant, k),
                     "rr": reciprocal_rank(ranked, relevant), "missing": sorted(relevant - set(ranked[:k]))})
    return {f"recall@{k}": round(mean(r["recall"] for r in rows), 3),
            "mrr": round(mean(r["rr"] for r in rows), 3), "rows": rows}


if __name__ == "__main__":
    test = load_retrieval_cases("test")
    print(f"test split: {len(test)} cases · recall@3 sanity = {recall_at_k(['d3', 'd1', 'd7'], {'d1', 'd2'}, 3)}")
