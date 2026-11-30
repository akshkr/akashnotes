# atlas/cli.py: from the project root, uv run python -m atlas.cli [demo]
#   triage 22 · batch 3 · resume triage-22 [--approve-all]
# Env: ORBIT_DATA; OPENAI_API_KEY for live · State: ATLAS_STATE_DIR (default .atlas/) · Services: none
from __future__ import annotations

import getpass
import json
import sqlite3
import sys

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from atlas.actions import AuditLog, MockTracker
from atlas.config import STATE_DIR
from atlas.investigator import db_rows
from atlas.triage import build_triage_graph


def open_thread(thread_id: str):
    """Same thread_id = same case file, today or tomorrow. A new id starts over."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    saver = SqliteSaver(sqlite3.connect(str(STATE_DIR / "triage.sqlite"), check_same_thread=False))
    return build_triage_graph(saver), {"configurable": {"thread_id": thread_id}, "recursion_limit": 30}


def triage(issue_id: int) -> None:
    app, cfg = open_thread(f"triage-{issue_id}")
    if app.get_state(cfg).values:
        print(f"#{issue_id}: already started; use resume triage-{issue_id}")
        return
    out = app.invoke({"issue_id": issue_id}, cfg)
    p = out["proposal"]
    print(f"#{issue_id} flags={p['flags']} needs_human={p['needs_human']} labels={p['labels']} dup={p['duplicate_of']}")
    for a in p["actions"]:
        print(f"  proposed {a['kind']:<15} key={a['idempotency_key']} {json.dumps(a['payload'])[:60]}")
    print("  paused for approval" if "__interrupt__" in out else "  nothing to approve")


def ask(proposal: dict) -> dict:
    decisions = {}
    for a in proposal["actions"]:
        try:
            ans = input(f"  {a['kind']} {json.dumps(a['payload'])[:100]}  approve/reject? ").strip().lower()
        except EOFError:  # no terminal (CI, a pipe): never approve by default
            ans = ""
        decisions[a["idempotency_key"]] = "approve" if ans == "approve" else "reject"
    return {"reviewer": getpass.getuser(), "decisions": decisions}


def resume(thread_id: str, approve_all: bool = False) -> None:
    app, cfg = open_thread(thread_id)
    snap = app.get_state(cfg)
    if not snap.next:
        print(f"{thread_id}: nothing pending")
        return
    proposal = snap.interrupts[0].value["proposal"]
    keys = [a["idempotency_key"] for a in proposal["actions"]]
    answer = ({"reviewer": getpass.getuser(), "decisions": dict.fromkeys(keys, "approve")}
              if approve_all else ask(proposal))
    out = app.invoke(Command(resume=answer), cfg)
    done = ", ".join(f"{r['kind']}={r['status']}" for r in out["applied"]) or "nothing applied"
    print(f"{thread_id}: {done}")


def batch(n: int) -> None:  # the newest open issues; approvals can wait until tomorrow
    for (issue_id,) in db_rows("SELECT id FROM issues WHERE state = 'open' ORDER BY id DESC LIMIT ?", n):
        triage(issue_id)


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["demo"]
    if cmd == "triage":
        triage(int(rest[0]))
    elif cmd == "batch":
        batch(int(rest[0]) if rest else 3)
    elif cmd == "resume":
        resume(rest[0], approve_all="--approve-all" in rest)
    else:  # demo: propose, approve, then a second resume proves nothing is applied twice
        triage(22)
        resume("triage-22", approve_all=True)
        resume("triage-22", approve_all=True)
        print("tracker writes:", len(MockTracker().actions()), "· audit:",
              [(e["kind"], e["outcome"]) for e in AuditLog(STATE_DIR / "audit.jsonl").entries()])
