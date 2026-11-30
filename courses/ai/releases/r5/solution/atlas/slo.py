# atlas/slo.py: request-based SLOs over Day 86's event log, error budgets, and $/request by route.
# Stdlib + atlas. Run: uv run python -m atlas.slo --days 7 > results/slo.json   (reads $ATLAS_STATE_DIR/events.db)
from __future__ import annotations

import json
import math
import os
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from atlas.monitoring import EventLog, RequestEvent, pct

Judge = Callable[[RequestEvent, "bool | None"], "bool | None"]   # (event, checks passed?) -> good? None = skip


@dataclass(frozen=True)
class SLO:
    name: str
    sli: str                   # a key of SLIS
    target: float              # share of counted requests that must be good
    window_days: int = 30


@dataclass(frozen=True)
class SLOResult:
    name: str
    target: float
    actual: float
    budget_left: float         # 1.0 untouched, 0 spent, < 0 missed
    n: int = 0


# Thresholds are PLACEHOLDERS: Stage B p95 x ~1.5, then revisit after a week of real traffic.
SLIS: dict[str, Judge] = {
    "non_5xx": lambda e, ok: e.status < 500,                    # 429s and degraded 200s are the plan working
    "ask_under_4s": lambda e, ok: e.latency_ms <= 4_000 if e.route == "ask" and e.status == 200 else None,
    "ttft_under_1500ms": lambda e, ok: e.ttft_ms <= 1_500 if e.ttft_ms is not None else None,
    "online_checks_pass": lambda e, ok: ok,                     # None unless Day 86 sampled the request
    "ask_under_0_002_usd": lambda e, ok: e.cost_usd <= 0.002 if e.route == "ask" and e.status == 200 else None,
}
SLOS = [SLO("availability", "non_5xx", 0.995), SLO("ask_latency", "ask_under_4s", 0.95),
        SLO("ttft", "ttft_under_1500ms", 0.95), SLO("quality", "online_checks_pass", 0.95),
        SLO("ask_cost", "ask_under_0_002_usd", 0.95)]

def checks_by_request(log: EventLog, events: list[RequestEvent]) -> dict[str, bool]:
    """A request passes only if every code check on it passed (the same rule as Day 86's metrics())."""
    passed: dict[str, bool] = {}
    for s in log.scores(events):
        if s.source == "code":
            passed[s.request_id] = passed.get(s.request_id, True) and s.passed
    return passed


def slo_report(log: EventLog, window_days: int, slos: list[SLO] = SLOS) -> list[SLOResult]:
    """One SLOResult per SLO over the last window_days: the share of counted requests that were good."""
    events = log.window(window_days * 24 * 60)
    passed, out = checks_by_request(log, events), []
    for slo in slos:
        verdicts = [v for e in events if (v := SLIS[slo.sli](e, passed.get(e.request_id))) is not None]
        actual = sum(verdicts) / len(verdicts) if verdicts else math.nan   # no data is NOT 100%
        budget = 1 - (1 - actual) / (1 - slo.target)
        out.append(SLOResult(slo.name, slo.target, round(actual, 4), round(budget, 3), len(verdicts)))
    return out


def budget_minutes(slo: SLO) -> float:
    """The time reading of a budget: 99.5% over 30 days allows 216 minutes of full outage."""
    return (1 - slo.target) * slo.window_days * 24 * 60

def cost_per_request(log: EventLog, by: str = "route", window_days: int = 30) -> dict[str, dict[str, float]]:
    """$/request from real usage, per route (or model, or tenant_id). Cache hits count, at $0."""
    groups: dict[str, list[RequestEvent]] = {}
    for e in log.window(window_days * 24 * 60):
        if e.status == 200:
            groups.setdefault(str(getattr(e, by)), []).append(e)
    out = {}
    for key, evs in sorted(groups.items()):
        costs, misses = [e.cost_usd for e in evs], [e.cost_usd for e in evs if not e.cached]
        hits = sum(bool(e.cached) for e in evs)
        out[key] = {"n": len(evs), "mean": sum(costs) / len(evs), "p50": pct(costs, 50), "p95": pct(costs, 95),
                    "p95_ms": pct([e.latency_ms for e in evs], 95), "cache_hit": hits / len(evs),
                    "saved_usd": hits * (sum(misses) / len(misses) if misses else 0.0)}   # Day 85's lever, priced
    return out


if __name__ == "__main__":
    days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
    log = EventLog(Path(os.environ.get("ATLAS_STATE_DIR", ".atlas")) / "events.db")
    print(json.dumps({"slos": [asdict(r) for r in slo_report(log, days)],
                      "cost": cost_per_request(log, window_days=days)}, indent=1))
