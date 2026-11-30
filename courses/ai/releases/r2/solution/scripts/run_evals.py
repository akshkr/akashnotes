# scripts/run_evals.py: NEW. Retrieval (test split) + 35 answer cases + 20 ACL probes ->
# reports/r2_eval.{json,md}; exit 1 if any gate fails. Run: uv run python -m scripts.run_evals
# Env: OPENAI_API_KEY, ATLAS_INDEX, ATLAS_RERANKER · ≈ $0.10 per full run (as of 2026-11, verify)
import argparse
import asyncio
import json
import random
import sys
from pathlib import Path

from atlas.evals.answers import judge_tracker, load_qa_cases, score_case
from atlas.evals.retrieval import evaluate_retrieval, load_retrieval_cases
from atlas.llm import percentile, tracker
from atlas.rag import SearchIndex, build_context, make_index, retrieve, run_rag
from atlas.schemas import load_issues

# A little below YOUR baseline, so run-to-run noise doesn't fail the build (Day 47 hardens this).
GATES: dict[str, float] = {"recall@5": 0.80, "mrr": 0.70, "faithfulness": 0.85, "correctness": 0.75,
                           "abstains": 0.85, "cites_gold": 0.75, "acl_leaks": 0}
LOWER_IS_BETTER = {"acl_leaks"}
CHECKS = ("faithfulness", "correctness", "abstains", "cites_gold")
REPORTS = Path("reports")


async def answer_rows(index: SearchIndex, cases: list[dict], concurrency: int = 5) -> list[dict]:
    sem = asyncio.Semaphore(concurrency)

    def one(case: dict) -> dict:
        run = run_rag(case["question"], index=index)              # anonymous: groups=("public",)
        return {"id": case["id"], "latency_s": run.latency_s, **score_case(case, run, build_context(run.hits)[0])}

    async def bounded(case: dict) -> dict:
        async with sem:
            return await asyncio.to_thread(one, case)

    return list(await asyncio.gather(*(bounded(c) for c in cases)))


def rate(rows: list[dict], name: str) -> float:
    values = [r[name] for r in rows if r.get(name) is not None]
    return round(sum(values) / len(values), 3) if values else 0.0


def acl_leaks(index: SearchIndex, probes: list[str]) -> int:
    """Anonymous searches must never return a chunk only maintainers may read."""
    return sum(1 for q in probes for h in index.hybrid_search(q, k=10, groups=("public",))
               if "public" not in h.chunk.metadata["allowed_groups"])


def run_all_evals(index: SearchIndex, *, sample: int | None = None) -> dict:
    cases = load_qa_cases()
    if sample:
        cases = random.Random(0).sample(cases, min(sample, len(cases)))   # the same sample every run
    retrieval = evaluate_retrieval(lambda q: retrieve(q, index=index, k=20), load_retrieval_cases("test"))
    spent = tracker.total_usd
    rows = asyncio.run(answer_rows(index, cases))
    latencies = [r["latency_s"] for r in rows]
    return {"recall@5": retrieval["recall@5"], "mrr": retrieval["mrr"], **{c: rate(rows, c) for c in CHECKS},
            "acl_leaks": acl_leaks(index, [i.title for i in load_issues()[:20]]),
            "usd_per_request": round((tracker.total_usd - spent) / len(rows), 5),
            "p50_s": round(percentile(latencies, 50), 2), "p95_s": round(percentile(latencies, 95), 2),
            "judge_usd": round(judge_tracker.total_usd, 4), "n": len(rows),
            "failing_cases": [r["id"] for r in rows if any(r.get(c) is False for c in CHECKS)],
            "retrieval_misses": [r["id"] for r in retrieval["rows"] if r["missing"]]}


def check_gates(scores: dict) -> list[str]:
    fails = []
    for name, bar in GATES.items():
        low = name in LOWER_IS_BETTER
        if not (scores[name] <= bar if low else scores[name] >= bar):
            fails.append(f"{name} = {scores[name]} (gate {'<=' if low else '>='} {bar})")
    return fails


def write_report(scores: dict, fails: list[str]) -> None:
    REPORTS.mkdir(exist_ok=True)
    baseline_path = REPORTS / "r2_baseline.json"        # copy a good run here to get a diff column
    base = json.loads(baseline_path.read_text()) if baseline_path.exists() else {}
    lines = ["| metric | value | baseline | gate |", "|---|---|---|---|"]
    lines += [f"| {k} | {scores[k]} | {base.get(k, '-')} | {GATES.get(k, '-')} |"
              for k in [*GATES, "usd_per_request", "p50_s", "p95_s"]]
    lines += ["", f"n = {scores['n']} answer cases · failing: {', '.join(scores['failing_cases']) or 'none'}",
              f"GATE {'FAIL: ' + '; '.join(fails) if fails else 'PASS'}"]
    (REPORTS / "r2_eval.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (REPORTS / "r2_eval.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=None, help="answer cases to run (default: all 35)")
    args = parser.parse_args()                         # before make_index(), so --help needs no database
    scores = run_all_evals(make_index(), sample=args.sample)
    fails = check_gates(scores)
    write_report(scores, fails)
    sys.exit(1 if fails else 0)
