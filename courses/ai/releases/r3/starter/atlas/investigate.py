# atlas/investigate.py: one durable, traced run per thread_id, plus the 5-issue smoke set.
# Run from the project root: python -m atlas.investigate 22 · python -m atlas.investigate --smoke
# Install: uv add langgraph-checkpoint-sqlite · Env: OPENAI_API_KEY optional · Services: none
from __future__ import annotations

import json
import sqlite3
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import quantiles

from langgraph.checkpoint.sqlite import SqliteSaver

from atlas.config import DATA_DIR, MODEL, STATE_DIR
from atlas.graph import AgentConfig, build_investigator_graph
from atlas import llm  # module import: InvestigationResult has a field named cost_usd
from atlas.schemas import Diagnosis
from atlas.tools import TOOL_COSTS, read_issue
from atlas.tracing import setup_tracing, step_span


def make_checkpointer(path: str | Path) -> SqliteSaver:  # built on Day 54: lives as long as the process
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))


def thread_config(thread_id: str, recursion_limit: int) -> dict:  # built on Day 54
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": recursion_limit}


@dataclass
class InvestigationResult:  # Day 48's answer-or-partial result, with `diagnosis` as the answer
    # and `steps` as a count of model calls
    diagnosis: Diagnosis
    stop_reason: str
    steps: int
    usage: dict
    cost_usd: float
    partial: bool
    thread_id: str


def investigate(issue_id: int, thread_id: str | None = None, *, config: AgentConfig = AgentConfig(),
                db_path: str | Path = STATE_DIR / "checkpoints.sqlite", **hooks) -> InvestigationResult:
    """Same thread_id = same case file: unfinished runs resume, finished ones return as saved."""
    thread_id = thread_id or f"issue-{issue_id}"
    cfg = thread_config(thread_id, recursion_limit=4 * config.max_steps + 12)  # above every legal path
    app = build_investigator_graph(checkpointer=make_checkpointer(db_path), config=config, **hooks)
    fees_before = sum(TOOL_COSTS.values())
    with step_span("investigate", "agent", **{"atlas.issue_id": issue_id, "atlas.thread_id": thread_id}):
        snap = app.get_state(cfg)
        if snap.next:  # crashed or paused part-way: continue from the last checkpoint
            out = app.invoke(None, cfg, durability="sync")
        elif snap.values:  # already finished: no model call, $0
            out = snap.values
        else:  # durability="sync": each checkpoint is on disk before the next node starts
            start = {"thread_id": thread_id, "issue": read_issue(issue_id).model_dump()}
            out = app.invoke(start, cfg, durability="sync")
    u = out["usage"]
    cost = llm.cost_usd(MODEL, u["input_tokens"], u["output_tokens"]) + sum(TOOL_COSTS.values()) - fees_before
    return InvestigationResult(Diagnosis.model_validate(out["diagnosis"]), out["stop_reason"], out["steps"],
                               u, cost, out["stop_reason"] != "done", thread_id)

GOLD = Path("eval/investigator_gold.jsonl")


def load_gold(path: Path = GOLD) -> list[dict]:
    if path.exists():
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    print(f"{path} missing: deriving rows from triage_gold.jsonl (no must_cite_docs)", file=sys.stderr)
    rows = [json.loads(x) for x in (DATA_DIR / "eval" / "triage_gold.jsonl").read_text().splitlines() if x]
    return [{"issue_id": r["issue_id"], "must_cite_docs": [], "needs_human": r["needs_human"],
             "should_find_issues": [r["duplicate_of"]] if r["duplicate_of"] else [], "smoke": i < 5}
            for i, r in enumerate(rows)]


def smoke(rows: list[dict], out_path: Path = Path("runs/r3_smoke.json"), **kw) -> dict:
    tag, report = time.strftime("%Y%m%d-%H%M%S"), []
    for row in (r for r in rows if r.get("smoke")):
        t0 = time.monotonic()
        res = investigate(row["issue_id"], f"smoke-{row['issue_id']}-{tag}", **kw)
        cited = {c.doc_id for c in res.diagnosis.doc_citations}
        rec = {"issue_id": row["issue_id"], "steps": res.steps, "stop_reason": res.stop_reason,
               "cost_usd": round(res.cost_usd, 5), "seconds": round(time.monotonic() - t0, 2),
               "cites": len(cited), "must_cite": set(row["must_cite_docs"]) <= cited,
               "dup_found": set(row["should_find_issues"]) <= set(res.diagnosis.similar_issue_ids),
               "needs_human_ok": res.diagnosis.needs_human == row["needs_human"]}
        report.append(rec)
        print(f"#{rec['issue_id']} steps={rec['steps']} stop={rec['stop_reason']} cost=${rec['cost_usd']:.4f} "
              f"cites={rec['cites']} must_cite={'ok' if rec['must_cite'] else 'MISS'} "
              f"dup={'ok' if rec['dup_found'] else 'MISS'}")
    return summarize(report, out_path)


def summarize(report: list[dict], out_path: Path) -> dict:
    if not report:
        raise SystemExit("no rows with smoke: true")
    n, secs = len(report), [r["seconds"] for r in report]
    rate = lambda key: sum(r[key] for r in report) / n
    summary = {"n": n, "mean_steps": sum(r["steps"] for r in report) / n,
               "usd_per_issue": sum(r["cost_usd"] for r in report) / n,
               "p95_seconds": quantiles(secs, n=20, method="inclusive")[-1] if n > 1 else secs[0],
               "stop_reasons": dict(Counter(r["stop_reason"] for r in report)),
               "must_cite_rate": rate("must_cite"), "dup_rate": rate("dup_found"),
               "needs_human_agreement": rate("needs_human_ok")}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"summary": summary, "rows": report}, indent=2))
    print(f"wrote {out_path}")
    print(f"| D61 | R3 investigator | {summary['mean_steps']:.1f} steps | ${summary['usd_per_issue']:.4f}/issue "
          f"| p95 {summary['p95_seconds']:.1f}s | {summary['stop_reasons']} | must-cite "
          f"{summary['must_cite_rate']:.0%} · dup {summary['dup_rate']:.0%} |")
    return summary


if __name__ == "__main__":
    setup_tracing("atlas-r3")
    args = sys.argv[1:]
    if args and args[0].isdigit():
        r = investigate(int(args[0]), args[1] if len(args) > 1 else None)
        print(r.diagnosis.model_dump_json(indent=2))
        print(f"stop={r.stop_reason} steps={r.steps} cost=${r.cost_usd:.4f} partial={r.partial} thread={r.thread_id}")
    else:
        smoke(load_gold())
