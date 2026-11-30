# atlas/ship/approvals.py: proof 2, risky actions wait for a person and every decision is audited.
# Run from the project root: python -m atlas.ship.approvals 22   (then type approve / edit / reject)
# Install: nothing new (see pyproject.toml) · Env: ORBIT_DATA; OPENAI_API_KEY optional · Services: none
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Literal

from langgraph.types import Command, interrupt
from pydantic import BaseModel, ValidationError, model_validator

from atlas.config import STATE_DIR
from atlas.graph import AgentConfig, build_investigator_graph
from atlas.investigate import make_checkpointer, thread_config
from atlas.tools import MockTracker, read_issue


class ApprovalDecision(BaseModel):  # built on Day 55
    action: Literal["approve", "edit", "reject"]
    edited_args: dict | None = None
    reason: str | None = None
    reviewer: str = "unknown"

    @model_validator(mode="after")
    def edit_needs_args(self) -> "ApprovalDecision":
        if self.action == "edit" and not self.edited_args:
            raise ValueError("edit needs edited_args")
        return self


def parse_decision(raw: object) -> ApprovalDecision:  # fail closed: anything malformed is a reject
    try:
        return ApprovalDecision.model_validate(raw)
    except ValidationError as exc:
        return ApprovalDecision(action="reject", reason=f"invalid decision ({exc.error_count()} errors)")


class AuditLog:  # built on Day 55: append-only JSONL, one line per request_id
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def entries(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text().splitlines()] if self.path.exists() else []

    def record(self, **entry: Any) -> bool:
        if any(e["request_id"] == entry["request_id"] for e in self.entries()):
            return False  # the node re-ran on resume: this decision is already on file
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **entry}) + "\n")
        return True


@dataclass
class RiskPolicy:
    """Policy as code. review_reasons() == [] means auto-approve (still audited)."""
    ask_labels: tuple[str, ...] = ("S1", "security")
    rules: list[Callable[[str, dict], str | None]] = field(default_factory=list)  # extra checks

    def review_reasons(self, tool: str, args: dict) -> list[str]:
        reasons = [why for rule in self.rules if (why := rule(tool, args))]
        if tool == "post_comment":
            reasons.append("public comment; cannot be unsent")
        elif tool == "add_label":
            label = str(args.get("label", ""))
            reasons += [f"label {label!r} contains {w!r}" for w in self.ask_labels if w.lower() in label.lower()]
        else:
            reasons.append(f"unknown tool {tool!r} (fail closed)")
        return reasons


def make_approval_node(policy: RiskPolicy, audit: AuditLog, ttl: timedelta = timedelta(hours=4)):
    """Day 55's interrupt() behind Day 61's approval_node hook: it reads `proposed` from state and
    returns `decisions`, the shape `act` consumes. Risky actions wait for a person; every decision
    is audited once."""
    def approval(state: dict) -> dict:
        decisions = []
        for i, prop in enumerate(state.get("proposed", [])):
            request_id = f"{state['thread_id']}:{i}:{prop['tool']}"  # identical on every re-run
            reasons = policy.review_reasons(prop["tool"], prop["args"])
            if not reasons:
                d = ApprovalDecision(action="approve", reason="auto: low risk", reviewer="policy")
            else:  # everything above re-runs on resume, so it stays free of side effects
                expires = (datetime.now(timezone.utc) + ttl).isoformat()
                d = parse_decision(interrupt({"request_id": request_id, "tool": prop["tool"],
                                              "args": prop["args"], "reasons": reasons, "expires_at": expires}))
            if d.action == "edit" and set(d.edited_args) - set(prop["args"]):  # no new fields
                d = ApprovalDecision(action="reject", reason="edit added unknown fields", reviewer=d.reviewer)
            elif d.action == "edit":
                d = d.model_copy(update={"edited_args": {**prop["args"], **d.edited_args}})
            audit.record(request_id=request_id, thread_id=state["thread_id"], tool=prop["tool"],
                         args=prop["args"], decision=d.action, edited_args=d.edited_args,
                         reason=d.reason, reviewer=d.reviewer, reasons=reasons)
            decisions.append(d.model_dump())
        return {"decisions": decisions}
    return approval


def review_cli(request: dict) -> dict:
    print(f"\n[approval] {request['tool']} on #{request['args'].get('issue_id')}: {'; '.join(request['reasons'])}")
    print(json.dumps(request["args"], indent=2)[:1500])
    try:
        answer = input("approve / edit / reject? ").strip().lower()
        if answer == "edit":
            return {"action": "edit", "edited_args": {"body": input("new body: ")}, "reviewer": "cli"}
    except EOFError:  # no terminal (CI, a pipe): never approve by default
        answer = ""
    ok = answer in ("approve", "reject")
    return {"action": answer if ok else "reject", "reviewer": "cli", "reason": None if ok else "no valid answer"}


def run_with_approvals(issue_id: int, thread_id: str, decide: Callable[[dict], dict], *,
                       policy: RiskPolicy | None = None, audit: AuditLog | None = None, tracker=None,
                       llm=None, db_path: str | Path = STATE_DIR / "checkpoints.sqlite") -> dict:
    audit = audit or AuditLog(STATE_DIR / "audit.jsonl")
    app = build_investigator_graph(checkpointer=make_checkpointer(db_path), tracker=tracker, llm=llm,
                                   approval_node=make_approval_node(policy or RiskPolicy(), audit))
    cfg = thread_config(thread_id, recursion_limit=4 * AgentConfig().max_steps + 12)
    snap = app.get_state(cfg)
    if snap.values and not snap.next:
        return snap.values  # finished earlier: nothing to ask, nothing to redo
    start = None if snap.next else {"thread_id": thread_id, "issue": read_issue(issue_id).model_dump()}
    out = app.invoke(start, cfg, durability="sync")
    while out.get("__interrupt__"):  # one pending request at a time, in order
        request = out["__interrupt__"][0].value
        late = datetime.now(timezone.utc) > datetime.fromisoformat(request["expires_at"])
        answer = {"action": "reject", "reason": "approval expired", "reviewer": "sweeper"} if late else decide(request)
        out = app.invoke(Command(resume=answer), cfg, durability="sync")
    return out


if __name__ == "__main__":
    issue = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    tracker = MockTracker(STATE_DIR / "tracker_actions.jsonl")
    out = run_with_approvals(issue, f"approve-{issue}-{time.strftime('%H%M%S')}", review_cli, tracker=tracker)
    print("decisions:", [d["action"] for d in out["decisions"]], "· effects written:", len(out.get("effects", [])))
    print("audit:", json.dumps(AuditLog(STATE_DIR / "audit.jsonl").entries()[-1], default=str)[:160])
