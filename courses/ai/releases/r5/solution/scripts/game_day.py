# scripts/game_day.py: inject a fault, replay traffic, time detection and recovery, draft the postmortem.
# Install: none (stdlib). Simulated clock + in-process Atlas stand-in, so a 10-minute drill takes ~1 s.
from __future__ import annotations

import argparse
import random
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Event:                       # compact Day 86 RequestEvent: one replayed request
    t: float
    ok: bool                       # HTTP success
    fallback: bool                 # answered by the fallback model
    passed: bool                   # the sampled online check passed (Day 86)
    tokens: int = 1_200
    flagged: bool = False          # a guardrail fired (Day 70)


@dataclass
class DrillReport:
    scenario: str
    mttd_s: float | None = None    # fault start → first alert
    mttr_s: float | None = None    # fault start → alerts clear after the mitigation
    alerts: list[str] = field(default_factory=list)
    timeline: list[tuple[float, str]] = field(default_factory=list)


def rate(window: list[Event], attr: str) -> float:
    return sum(getattr(e, attr) for e in window) / max(len(window), 1)


FOR_TICKS = 3                      # a rule must hold for 3 evaluations (30 s) before it pages
ALERTS: dict[str, Callable[[list[Event]], bool]] = {    # compact Day 86 AlertRules, last 60 s
    "error_rate_high": lambda w: 1 - rate(w, "ok") > 0.05,
    "pass_rate_low": lambda w: rate(w, "passed") < 0.75,
}
RUNBOOK_FIRST_LEVER = {"provider_outage": "fallback force", "quality_regression": "index use v1"}

class SimAtlas:
    """In-process stand-in for the API: only the fault and the operator's lever change its behaviour."""

    def __init__(self, scenario: str, seed: int = 7) -> None:
        self.scenario, self.rng = scenario, random.Random(seed)
        self.fault_on = False
        self.lever: str | None = None              # what the responder ran, e.g. "fallback force"

    def send(self, t: float) -> Event:
        r = self.rng.random()
        if self.fault_on and self.scenario == "provider_outage":
            if self.lever == "fallback force":     # skip the dead primary straight away
                return Event(t, ok=True, fallback=True, passed=r < 0.88)
            return Event(t, ok=r > 0.3, fallback=r > 0.3, passed=0.3 < r < 0.85)   # timeouts, then fallback
        if self.fault_on and self.scenario == "quality_regression" and self.lever != "index use v1":
            return Event(t, ok=True, fallback=False, passed=r < 0.6)   # a third of docs missing: wrong, not down
        return Event(t, ok=True, fallback=False, passed=r < 0.9)


def scripted_responder(scenario: str, *, delay_s: float) -> Callable[[float, list[str]], str | None]:
    """Stands in for you: runs the runbook's first lever delay_s after the first alert."""
    first: list[float] = []

    def respond(t: float, firing: list[str]) -> str | None:
        first[:] = first or [t]
        return RUNBOOK_FIRST_LEVER.get(scenario) if t - first[0] >= delay_s else None
    return respond

def run_game_day(scenario: str, *, minutes: int = 10, fault_at_s: int = 120, rps: int = 3,
                 atlas: SimAtlas | None = None,
                 responder: Callable[[float, list[str]], str | None] | None = None) -> DrillReport:
    atlas = atlas or SimAtlas(scenario)
    responder = responder or scripted_responder(scenario, delay_s=120)
    rep, events, streak = DrillReport(scenario), [], {}
    for t in range(0, minutes * 60, 10):                       # one tick = 10 simulated seconds
        if t == fault_at_s:
            atlas.fault_on = True
            rep.timeline.append((t, f"fault injected: {scenario}"))
        events += [atlas.send(t) for _ in range(rps * 10)]
        window = [e for e in events if e.t > t - 60]
        for name, rule in ALERTS.items():
            streak[name] = streak.get(name, 0) + 1 if rule(window) else 0
        firing = [name for name, n in streak.items() if n >= FOR_TICKS]
        for name in firing:
            if name not in rep.alerts:
                rep.alerts.append(name)
                rep.timeline.append((t, f"ALERT {name}"))
                rep.mttd_s = t - fault_at_s if rep.mttd_s is None else rep.mttd_s
        if firing and atlas.lever is None and (lever := responder(t, firing)):
            atlas.lever = lever
            rep.timeline.append((t, f"mitigation: atlas_ops {lever}"))
        if atlas.lever and not firing and rep.mttr_s is None:
            rep.mttr_s = t - fault_at_s
            rep.timeline.append((t, "recovered: all alerts clear"))
    return rep

def minutes(s: float | None) -> str:
    return "not reached" if s is None else f"{s / 60:.1f} min"


def postmortem(rep: DrillReport) -> str:
    lines = [f"# Postmortem (blameless): game day `{rep.scenario}`", "",
             f"- Time to detect: {minutes(rep.mttd_s)} · time to recover: {minutes(rep.mttr_s)}",
             f"- Alerts: {', '.join(rep.alerts) or 'none: a detection gap, write that up first'}", "",
             "## Timeline (seconds from drill start)"]
    lines += [f"- t={t:>4}s  {what}" for t, what in rep.timeline]
    lines += ["", "## Impact", "- Who was affected, for how long, how badly (from the dashboard)",
              "## Contributing factors (systems and gaps, never people)", "- ",
              "## Action items (owner · due date · ticket)", "- [ ] Fix the runbook step that slowed us down"]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run a game-day drill on a simulated clock")
    ap.add_argument("--scenario", action="append", choices=sorted(RUNBOOK_FIRST_LEVER))
    ap.add_argument("--responder-delay", type=float, default=120, help="seconds you take to act")
    args = ap.parse_args()
    for scenario in args.scenario or sorted(RUNBOOK_FIRST_LEVER):
        rep = run_game_day(scenario, responder=scripted_responder(scenario, delay_s=args.responder_delay))
        print(f"{scenario:<19} detect={minutes(rep.mttd_s):<8} recover={minutes(rep.mttr_s):<8} {rep.alerts}")
    print("\n" + postmortem(rep))
