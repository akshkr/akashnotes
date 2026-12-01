# scripts/release_gate.py: after a prod deploy, replay traffic through the canary, then ramp it one step or roll back.
# Run on the prod host: docker compose exec -T api python -m scripts.release_gate --replay 1000
# Exit 0 = promote or hold (a hold keeps the canary %: re-run later), 1 = rollback (canary set to 0%). ~$0.50 on gpt-6-luna.
# Day 87's ramp: 10 -> 25 -> 50 -> 100%, one step per run, each step baked (a business day before 100%).
# A person runs each step; at 100%, pinning the candidate and deleting the canary is a reviewed PR.
from __future__ import annotations

import json
import math
import os
import re
import sys
import threading
import time
from pathlib import Path

from atlas.api.auth import KeyStore
from atlas.api.pipeline import AskResult
from atlas.flags import GUARDS, VariantStats, canary_gate, load_release
from atlas.monitoring import EventLog, pct
from atlas.slo import checks_by_request
from scripts.replay_traffic import replay_traffic

STATE = Path(os.environ.get("ATLAS_STATE_DIR", ".atlas"))
RELEASE = Path(os.environ.get("ATLAS_RELEASE_FILE", "release.toml"))
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
RAMP = (10, 25, 50, 100)                                 # Day 87; a rollback sets 0


def next_pct(current: int) -> int:
    """The ramp step after `current`: a promote raises the threshold, so nobody on v4 goes back to v3."""
    return next((p for p in RAMP if p > current), 100)


def load_gold(path: Path | None = None) -> dict[str, frozenset[str]]:
    """Gold question -> the docs a right answer must cite. Live questions have no such list."""
    lines = (path or DATA_DIR / "eval/qa_gold.jsonl").read_text().splitlines()
    return {r["question"]: frozenset(r["citations"]) for r in map(json.loads, filter(str.strip, lines))}


class GoldCitations:
    """replay_traffic's on_result hook: for each gold answer, per variant, did it cite every doc it needs?
    Day 87's citation rate. `citations > 0` can't see a change that drops a needed doc; this can."""

    def __init__(self, gold: dict[str, frozenset[str]]) -> None:
        self.gold, self.lock = gold, threading.Lock()
        self.hits: dict[str, list[bool]] = {"control": [], "canary": []}

    def __call__(self, question: str, tenant: str, user: str, status: int, body: dict) -> None:
        if status != 200 or question not in self.gold:
            return                                       # errors count in error_rate; no gold, no verdict
        r = AskResult.model_validate(body)
        cited = {c.doc_id for c in r.answer.citations}
        with self.lock:                                  # replay workers call this from 8 threads
            self.hits.setdefault(r.variant, []).append(self.gold[question] <= cited)


def variant_stats(log: EventLog, minutes: int, gold_hits: dict[str, list[bool]]) -> dict[str, VariantStats]:
    """Day 87's VariantStats: pass rate, p95, cost and errors from Day 86's event log (R5 writes `variant` on
    every row); the citation rate from the replayed gold questions only, with its own sample count."""
    events = [e for e in log.window(minutes) if e.route == "ask"]
    checks, out = checks_by_request(log, events), {}
    rate = lambda xs: sum(xs) / len(xs) if xs else math.nan
    for v in ("control", "canary"):
        ev = [e for e in events if e.variant == v]
        ok = [e for e in ev if e.status < 500]
        cites = gold_hits.get(v, [])
        out[v] = VariantStats(n=len(ev), pass_rate=rate([checks[e.request_id] for e in ev if e.request_id in checks]),
                              citation_rate=rate(cites),
                              p95_ms=pct([e.latency_ms for e in ok], 95),
                              cost_per_request=rate([e.cost_usd for e in ev]),
                              error_rate=rate([e.status >= 500 for e in ev]), n_gold=len(cites))
    return out

def set_canary_pct(path: Path, value: int) -> None:
    """Built on Day 87's helper (one canary per file). ReleaseWatcher picks the edit up: no redeploy."""
    path.write_text(re.sub(r"(?m)^pct = .*$", f"pct = {value}", path.read_text(), count=1))


def gate_keys(store: KeyStore, n: int = 100) -> dict[str, str]:
    """Canaries bucket by API key (Day 89), so the replay needs many keys. Revoked after the run."""
    return {f"gate-{i:03}": store.issue("release-gate", "internal", {"ask"}) for i in range(n)}


if __name__ == "__main__":
    current = load_release(RELEASE).canaries[0].pct
    if current in (0, 100):                              # nothing to compare: no canary, or no control
        print(f"canary at {current}%: " + ("turn it on at 10% first" if current == 0 else
              "after a day's bake, pin the candidate and delete the canary in a reviewed PR"))
        sys.exit(0)
    n = int(sys.argv[sys.argv.index("--replay") + 1]) if "--replay" in sys.argv else 1000
    store, start, gold = KeyStore(str(STATE / "keys.db")), time.time(), GoldCitations(load_gold())
    keys = gate_keys(store)
    try:
        print(replay_traffic(os.environ.get("ATLAS_API_URL", "http://localhost:8000"), keys=keys, n=n, rps=2.0,
                             on_result=gold))
        time.sleep(10)                                   # let Day 86's background checks land
    finally:
        for raw in keys.values():
            store.revoke(raw.split("_")[1])              # the key id, as seed_tenants prints it
    minutes = math.ceil((time.time() - start) / 60)
    decision = canary_gate(variant_stats(EventLog(STATE / "events.db"), minutes, gold.hits), GUARDS)
    print(decision)
    if decision.action != "hold":
        new = next_pct(current) if decision.action == "promote" else 0
        set_canary_pct(RELEASE, new)
        print(f"canary {current}% -> {new}%")
    sys.exit(1 if decision.action == "rollback" else 0)
