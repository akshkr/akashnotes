# scripts/chaos_drill.py: take the primary model down on staging, replay traffic, time detection and recovery.
# Run ON the staging API host (it reads the API's event log), e.g.:
#   docker compose exec -T api python -m scripts.chaos_drill --minutes 5
# Env: ATLAS_REDIS_URL, ATLAS_STATE_DIR, ATLAS_MODEL, ATLAS_DRILL_KEYS (JSON tenant -> key; not the demo key)
from __future__ import annotations

import json
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from atlas.chaos import set_chaos
from atlas.monitoring import RULES, AlertRule, EventLog, evaluate_alerts
from atlas.ops import get_redis, set_override
from scripts.game_day import DrillReport             # Day 88: scenario, mttd_s, mttr_s, alerts, timeline
from scripts.replay_traffic import replay_traffic    # Day 86

# New rule: R5's fallbacks keep error_rate near 0 in an outage, so page on the fallback share instead.
FALLBACK_SURGE = AlertRule("fallback_surge", "fallback", ">", 0.2, 5, 30, "page")
DRILL_RULES = [r for r in RULES if r.name in ("availability", "spend")] + [FALLBACK_SURGE]


@dataclass
class LaunchDrill(DrillReport):
    n: int = 0                          # responses during the fault window
    availability: float = 0.0           # non-5xx share; degraded answers count as available
    fallback_share: float = 0.0         # answered by a model other than the primary
    degraded_share: float = 0.0         # cited links only, no generated answer (Day 84)
    mitigated_s: float | None = None    # fault on -> runbook lever applied
    recovered_s: float | None = None    # fault off -> first answer from the primary again

def run_chaos_drill(base_url: str, *, keys: dict[str, str], minutes: float = 5, rps: float = 1.0,
                    redis=None, log: EventLog | None = None, down: set[str] | None = None,
                    lead_s: float = 60, tick_s: float = 10, responder_delay_s: float = 60,
                    send=None, workers: int = 8) -> LaunchDrill:
    redis = redis or get_redis(os.environ["ATLAS_REDIS_URL"])   # unset would silently use a private in-process store
    log = log or EventLog(Path(os.environ.get("ATLAS_STATE_DIR", ".atlas")) / "events.db")
    primary = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
    down = down or {primary}
    rep, seen, t0 = LaunchDrill("provider_outage"), [], time.time()
    clock = lambda: round(time.time() - t0, 1)
    note = lambda what: rep.timeline.append((clock(), what))
    on_result = lambda q, tenant, user, status, body: seen.append((clock(), status, body))
    replay = threading.Thread(target=replay_traffic, args=(base_url,), daemon=True, kwargs=dict(
        keys=keys, n=int((2 * lead_s + minutes * 60) * rps), rps=rps, send=send, workers=workers,
        on_result=on_result))
    replay.start()
    fault_on = fault_off = first_alert = None

    try:                                             # one pass every tick_s until the replay ends
        while replay.is_alive():
            t = clock()
            if fault_on is None and t >= lead_s:
                set_chaos(redis, down, actor="drill", reason="game day: provider outage")
                fault_on = t
                note(f"fault on: {', '.join(sorted(down))} return 503")
            if fault_on is not None and fault_off is None and t >= fault_on + minutes * 60:
                set_chaos(redis, set(), actor="drill", reason="game day: fault off")
                set_override(redis, "force_fallback", "", actor="drill", reason="runbook: undo the lever")
                fault_off = t
                note("fault off; runbook: atlas_ops fallback auto")
            firing = {a.rule for a in evaluate_alerts(log, DRILL_RULES)}
            for name in sorted(firing - set(rep.alerts)):
                rep.alerts.append(name)
                note(f"ALERT {name}")
                if fault_on is not None and rep.mttd_s is None:
                    rep.mttd_s, first_alert = round(t - fault_on, 1), t
            if first_alert and rep.mitigated_s is None and fault_off is None and t - first_alert >= responder_delay_s:
                set_override(redis, "force_fallback", "1", actor="drill", reason="runbook step 1: provider outage")
                rep.mitigated_s = round(t - fault_on, 1)
                note("mitigation: atlas_ops fallback force")
            if rep.mitigated_s is not None and rep.mttr_s is None and not firing:
                rep.mttr_s = round(t - fault_on, 1)
                note("alerts clear")
            time.sleep(tick_s)
    finally:                                         # a drill must never leave the fault on
        set_chaos(redis, set(), actor="drill", reason="drill ended")
        set_override(redis, "force_fallback", "", actor="drill", reason="drill ended")
    return summarize_drill(rep, seen, fault_on, fault_off, primary)

def summarize_drill(rep: LaunchDrill, seen: list, fault_on: float | None, fault_off: float | None,
                    primary: str) -> LaunchDrill:
    """Availability and shares over the fault window; recovery = first primary answer after fault off."""
    end = fault_off if fault_off is not None else float("inf")
    window = [(s, b) for t, s, b in seen if fault_on is not None and fault_on <= t < end]
    share = lambda test: round(sum(map(test, window)) / len(window), 4) if window else 0.0
    rep.n = len(window)
    rep.availability = share(lambda sb: sb[0] < 500)
    rep.fallback_share = share(lambda sb: sb[0] == 200 and (bool(sb[1].get("fallback")) or sb[1].get("model") != primary))
    rep.degraded_share = share(lambda sb: bool(sb[1].get("degraded")))
    back = [t for t, s, b in seen if fault_off is not None and t >= fault_off and s == 200
            and b.get("model") == primary and not b.get("fallback") and not b.get("cached")]
    rep.recovered_s = round(back[0] - fault_off, 1) if back else None
    return rep


if __name__ == "__main__":
    minutes = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 5.0
    base = os.environ.get("ATLAS_API_URL", "http://localhost:8000")
    rep = run_chaos_drill(base, keys=json.loads(os.environ["ATLAS_DRILL_KEYS"]), minutes=minutes)
    print(f"availability {rep.availability:.2%}  fallback {rep.fallback_share:.0%}  "
          f"degraded {rep.degraded_share:.0%}  n={rep.n}")
    print(f"detect {rep.mttd_s}s  mitigate {rep.mitigated_s}s  alerts clear {rep.mttr_s}s  "
          f"primary back {rep.recovered_s}s after fault off")
    for t, what in rep.timeline:
        print(f"  t={t:>6}s  {what}")
    out = Path(os.environ.get("ATLAS_RESULTS_DIR", "results"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "drill.json").write_text(json.dumps(asdict(rep), indent=1))
