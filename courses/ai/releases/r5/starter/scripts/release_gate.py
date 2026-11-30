# scripts/release_gate.py: after a prod deploy, replay traffic through the canary, then promote or roll back.
# Run on the prod host: docker compose exec -T api python -m scripts.release_gate --replay 1000
# Exit 0 = promote or hold (a hold keeps the canary %: re-run later), 1 = rollback (canary set to 0%). ~$0.50 on gpt-6-luna.
from __future__ import annotations

import math
import os
import re
import sys
import time
from pathlib import Path

from atlas.api.auth import KeyStore
from atlas.flags import GUARDS, VariantStats, canary_gate
from atlas.monitoring import EventLog, pct
from atlas.slo import checks_by_request
from scripts.replay_traffic import replay_traffic

STATE = Path(os.environ.get("ATLAS_STATE_DIR", ".atlas"))
RELEASE = Path(os.environ.get("ATLAS_RELEASE_FILE", "release.toml"))


def variant_stats(log: EventLog, minutes: int) -> dict[str, VariantStats]:
    """Day 87's VariantStats, computed from Day 86's event log (R5 writes `variant` on every row)."""
    events = [e for e in log.window(minutes) if e.route == "ask"]
    checks, out = checks_by_request(log, events), {}
    rate = lambda xs: sum(xs) / len(xs) if xs else math.nan
    for v in ("control", "canary"):
        ev = [e for e in events if e.variant == v]
        ok = [e for e in ev if e.status < 500]
        out[v] = VariantStats(n=len(ev), pass_rate=rate([checks[e.request_id] for e in ev if e.request_id in checks]),
                              citation_rate=rate([e.citations > 0 for e in ok]),
                              p95_ms=pct([e.latency_ms for e in ok], 95),
                              cost_per_request=rate([e.cost_usd for e in ev]),
                              error_rate=rate([e.status >= 500 for e in ev]))
    return out

def set_canary_pct(path: Path, value: int) -> None:
    """Built on Day 87's helper (one canary per file). ReleaseWatcher picks the edit up: no redeploy."""
    path.write_text(re.sub(r"(?m)^pct = .*$", f"pct = {value}", path.read_text(), count=1))


def gate_keys(store: KeyStore, n: int = 100) -> dict[str, str]:
    """Canaries bucket by API key (Day 89), so the replay needs many keys. Revoked after the run."""
    return {f"gate-{i:03}": store.issue("release-gate", "internal", {"ask"}) for i in range(n)}


if __name__ == "__main__":
    n = int(sys.argv[sys.argv.index("--replay") + 1]) if "--replay" in sys.argv else 1000
    store, start = KeyStore(str(STATE / "keys.db")), time.time()
    keys = gate_keys(store)
    try:
        print(replay_traffic(os.environ.get("ATLAS_API_URL", "http://localhost:8000"), keys=keys, n=n, rps=2.0))
        time.sleep(10)                                   # let Day 86's background checks land
    finally:
        for raw in keys.values():
            store.revoke(raw.split("_")[1])              # the key id, as seed_tenants prints it
    minutes = math.ceil((time.time() - start) / 60)
    decision = canary_gate(variant_stats(EventLog(STATE / "events.db"), minutes), GUARDS)
    print(decision)
    if decision.action != "hold":
        set_canary_pct(RELEASE, 100 if decision.action == "promote" else 0)
    sys.exit(1 if decision.action == "rollback" else 0)
