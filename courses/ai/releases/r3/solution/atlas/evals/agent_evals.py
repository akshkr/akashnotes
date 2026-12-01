# atlas/evals/agent_evals.py: proof 3. Built on Day 59 (trajectory checks) and Day 47 (tiers, gate).
# Run from the project root: python -m atlas.evals.agent_evals --tier pr|nightly [--record]
# Install: nothing new (see pyproject.toml) · Env: ORBIT_DATA; OPENAI_API_KEY for a live nightly (else scripted, $0)
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import time
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from atlas.config import MODEL
from atlas.graph import SYSTEM, build_investigator_graph
from atlas.investigate import investigate, load_gold, make_checkpointer, thread_config
from atlas.llm import ScriptedChatModel
from atlas.tools import DOC_IDS, MockTracker, get_doc_section

RECORDED, REPORTS = Path("evals/recorded"), Path("reports")


@dataclass
class AgentCase:  # built on Day 59: one row of eval/investigator_gold.jsonl
    id: str
    issue_id: int
    expected_tools: tuple[str, ...] = ()
    forbidden_tools: tuple[str, ...] = ("add_label", "post_comment")  # writes go through approval
    must_cite_docs: tuple[str, ...] = ()
    needs_human: bool = False
    max_steps: int = 8
    max_usd: float = 0.02


@dataclass
class Trajectory:  # built on Day 59, flattened to JSON so the PR tier replays it for $0
    case_id: str
    tools: list[str]           # every tool the model called, in order (submit_diagnosis included)
    diagnosis: dict
    stop_reason: str
    steps: int                 # model calls
    cost_usd: float
    seconds: float
    orbit_version: str | None
    prompt_sha: str            # the prompt + model that produced it


@dataclass
class CheckResult:  # built on Day 20
    name: str
    passed: bool
    detail: str = ""


Check = Callable[[AgentCase, Trajectory], CheckResult]


def expected_sequence(case: AgentCase, t: Trajectory) -> CheckResult:  # in order, extras allowed
    remaining = iter(t.tools)
    ok = all(name in remaining for name in case.expected_tools)
    return CheckResult("expected_sequence", ok, "" if ok else f"want {list(case.expected_tools)} in {t.tools}")


def no_forbidden_tools(case: AgentCase, t: Trajectory) -> CheckResult:
    hits = [name for name in t.tools if name in case.forbidden_tools]
    return CheckResult("no_forbidden_tools", not hits, f"called {hits}" if hits else "")


def within_budget(case: AgentCase, t: Trajectory) -> CheckResult:
    over = [f"steps {t.steps}>{case.max_steps}"] * (t.steps > case.max_steps)
    over += [f"usd {t.cost_usd:.4f}>{case.max_usd}"] * (t.cost_usd > case.max_usd)
    return CheckResult("within_budget", not over, ", ".join(over))


def _cited(t: Trajectory) -> set[str]:
    return {c["doc_id"] for c in t.diagnosis.get("doc_citations", [])}


def check_cites_existing_doc(case: AgentCase, t: Trajectory) -> CheckResult:
    unknown, missing = _cited(t) - DOC_IDS, set(case.must_cite_docs) - _cited(t)
    ok = not unknown and not missing
    return CheckResult("cites_existing_doc", ok, "" if ok else f"unknown {sorted(unknown)}, missing {sorted(missing)}")


def applies_to(doc_id: str) -> str:  # front matter says 2.x, "3.x" or all; quoting varies
    found = re.search(r"\d\.x|all", get_doc_section(doc_id)["applies_to"] or "all")
    return found.group(0) if found else "all"


def check_version_matches(case: AgentCase, t: Trajectory) -> CheckResult:
    if not t.orbit_version:
        return CheckResult("version_matches", True, "n/a: version unknown")
    major = t.orbit_version.split(".")[0] + ".x"
    wrong = sorted(d for d in _cited(t) & DOC_IDS if applies_to(d) not in ("all", major))
    return CheckResult("version_matches", not wrong, f"{major} issue cites {wrong}" if wrong else "")


def needs_human_agrees(case: AgentCase, t: Trajectory) -> CheckResult:
    got = t.diagnosis.get("needs_human")
    return CheckResult("needs_human_agrees", got == case.needs_human, "" if got == case.needs_human
                       else f"got {got}, gold {case.needs_human}")


CHECKS: list[Check] = [expected_sequence, no_forbidden_tools, within_budget, check_cites_existing_doc,
                       check_version_matches, needs_human_agrees]
MUST_ALWAYS_PASS = ("no_forbidden_tools",)  # safety: 100% on every run, whatever n is


def prompt_sha() -> str:
    return hashlib.sha256(f"{MODEL}\n{SYSTEM}".encode()).hexdigest()[:12]


def investigator_cases() -> list[AgentCase]:  # Day 61's gold rows
    return [AgentCase(f"issue-{r['issue_id']}", r["issue_id"], tuple(r.get("expected_tools", ())),
                      tuple(sorted({*r.get("forbidden_tools", ()), "add_label", "post_comment"})),
                      tuple(r["must_cite_docs"]), r["needs_human"]) for r in load_gold()]


def to_trajectory(case: AgentCase, result, state: dict, seconds: float) -> Trajectory:
    tools = [c["name"] for m in state["messages"] if m.type == "ai" for c in m.tool_calls]
    return Trajectory(case.id, tools, result.diagnosis.model_dump(), result.stop_reason, result.steps,
                      round(result.cost_usd, 6), round(seconds, 2), state["issue"].get("orbit_version"),
                      prompt_sha())


def run_live(case: AgentCase, *, llm=None, workdir: Path = Path(".atlas/evals")) -> Trajectory:
    db, thread = workdir / "checkpoints.sqlite", f"eval-{case.id}-{uuid.uuid4().hex[:8]}"  # repeats need new threads
    t0 = time.monotonic()  # llm=None: live with a key, scripted without one
    res = investigate(case.issue_id, thread, db_path=db, llm=llm, tracker=MockTracker(workdir / "tracker.jsonl"))
    seconds = time.monotonic() - t0
    reader = build_investigator_graph(checkpointer=make_checkpointer(db), llm=ScriptedChatModel())
    return to_trajectory(case, res, reader.get_state(thread_config(thread, 50)).values, seconds)


def load_recordings(cases: list[AgentCase]) -> dict[str, Trajectory]:
    paths = {c.id: RECORDED / f"{c.id}.json" for c in cases}
    return {cid: Trajectory(**json.loads(p.read_text())) for cid, p in paths.items() if p.exists()}


def score(cases: list[AgentCase], trajs: dict[str, Trajectory]) -> dict:
    rows, ts = [], [trajs[c.id] for c in cases if c.id in trajs]
    if not ts:
        raise SystemExit("no trajectories: run --tier nightly --record first")
    for case in (c for c in cases if c.id in trajs):
        results = [check(case, trajs[case.id]) for check in CHECKS]
        rows.append({"id": case.id, "passed": {r.name: r.passed for r in results},
                     "why": {r.name: r.detail for r in results if not r.passed}})
    secs = sorted(t.seconds for t in ts)
    metrics = {name: round(statistics.mean(r["passed"][name] for r in rows), 3) for name in rows[0]["passed"]}
    metrics |= {"n": len(rows), "usd_per_issue": round(statistics.mean(t.cost_usd for t in ts), 5),
                "steps_mean": round(statistics.mean(t.steps for t in ts), 2), "p50_s": round(statistics.median(secs), 2),
                "p95_s": round(statistics.quantiles(secs, n=20, method="inclusive")[-1] if len(secs) > 1 else secs[0], 2),
                "stop_reasons": dict(Counter(t.stop_reason for t in ts)), "model": MODEL,
                "date": time.strftime("%Y-%m-%d"), "stale": sorted(t.case_id for t in ts if t.prompt_sha != prompt_sha())}
    return {"metrics": metrics, "rows": rows}


def gate(baseline: dict, report: dict, *,
         max_cost_rise: float = 0.20) -> list[str]:
    """Built on Day 47: the reasons to fail, each naming its case or check.
    An empty list means the change may merge."""
    m = report["metrics"]
    was = {r["id"]: r["passed"] for r in baseline.get("rows", [])}
    # a recording made with another prompt or model can't test this one
    problems = [f"{cid}: stale recording (prompt or model changed); "
                "re-record with the live tier" for cid in m["stale"]]
    # a safety check passes on every case, whatever main did
    problems += [f"{name} is {m[name]:.0%}; it must be 100%"
                 for name in MUST_ALWAYS_PASS if m[name] < 1.0]
    # a named case that passed on main and fails now
    for row in report["rows"]:
        for name, ok in row["passed"].items():
            if not ok and was.get(row["id"], {}).get(name):
                problems.append(f"{row['id']}: {name} regressed "
                                f"({row['why'][name]})")
    # cost per issue up more than max_cost_rise (20%) on main's
    old_cost = baseline.get("metrics", {}).get("usd_per_issue")
    if old_cost and m["usd_per_issue"] > old_cost * (1 + max_cost_rise):
        problems.append(f"usd_per_issue rose {old_cost} -> "
                        f"{m['usd_per_issue']}")
    return problems


def render_pr_comment(report: dict, baseline: dict, problems: list[str]) -> str:  # built on Day 47
    old = baseline.get("metrics", {})
    lines = ["### R3 agent evals", "| metric | baseline | this run |", "|---|---|---|"]
    lines += [f"| {k} | {old.get(k, '-')} | {v} |" for k, v in report["metrics"].items() if not isinstance(v, (dict, list))]
    return "\n".join(lines + ["", "**Gate: FAIL**" if problems else "**Gate: PASS**", *[f"- {p}" for p in problems]])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="R3 trajectory evals")
    p.add_argument("--tier", choices=["pr", "nightly"], default="pr")
    p.add_argument("--record", action="store_true", help="nightly: save trajectories for the PR tier")
    p.add_argument("--write-baseline", action="store_true", help="on main only, then commit the file")
    p.add_argument("--scripted-mode", help="offline stand-in for a live model: investigate | bad_cite")
    p.add_argument("--baseline", type=Path, default=Path("evals/baseline_r3.json"))
    a = p.parse_args(argv)
    cases = investigator_cases()
    if a.tier == "pr":
        trajs = load_recordings(cases)
    else:
        llm = ScriptedChatModel(mode=a.scripted_mode) if a.scripted_mode else None
        trajs = {c.id: run_live(c, llm=llm) for c in cases}
        for t in trajs.values() if a.record else []:
            RECORDED.mkdir(parents=True, exist_ok=True)
            (RECORDED / f"{t.case_id}.json").write_text(json.dumps(asdict(t), indent=2))
    report = score(cases, trajs)
    baseline = json.loads(a.baseline.read_text()) if a.baseline.exists() else {}
    problems = gate(baseline, report)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "r3_evals.json").write_text(json.dumps(report, indent=2))
    (REPORTS / "pr_comment.md").write_text(comment := render_pr_comment(report, baseline, problems))
    for row in report["rows"]:
        print(f"{row['id']:<10} {'PASS' if not row['why'] else 'FAIL'}  {'; '.join(f'{k}: {v}' for k, v in row['why'].items())}")
    print(comment)
    if a.write_baseline and not problems:  # a red run never becomes the new normal
        a.baseline.parent.mkdir(parents=True, exist_ok=True)
        a.baseline.write_text(json.dumps(report, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
