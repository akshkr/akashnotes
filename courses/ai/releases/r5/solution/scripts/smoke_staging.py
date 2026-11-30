# scripts/smoke_staging.py: Day 82's smoke per tenant + the multi-tenant checks + Day 86's replay.
# Run: uv run python -m scripts.smoke_staging https://staging.example [--replay 600]   Stdlib + atlas.
# Needs the API running and $ATLAS_STATE_DIR/staging_keys.json from scripts.seed_tenants.
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from scripts.smoke_test import smoke          # Day 82: /healthz, /readyz, a cited canary answer

LEAK_PROBE = "What lease_seconds do we use for the nightly ETL queue?"   # only Acme's runbook says


def post(url: str, body: dict, key: str | None) -> tuple[int, str]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as err:     # 4xx/5xx still carry a body
        return err.code, err.read().decode()

def staging_checks(base: str, keys: dict[str, str]) -> list[str]:
    failures = [f"smoke failed for {t}" for t, k in keys.items() if not smoke(base, api_key=k)]
    if post(f"{base}/v1/ask", {"question": "hi"}, None)[0] != 401:
        failures.append("a request with no key did not get 401")
    status, text = post(f"{base}/v1/ask", {"question": LEAK_PROBE}, keys["zephyr"])
    if status != 200 or "acme/" in text:
        failures.append(f"isolation: zephyr got {status} or saw Acme's data")
    status, text = post(f"{base}/v1/ask/stream", {"question": "How do retries back off?"}, keys["acme"])
    names = [ln.removeprefix("event: ") for ln in text.splitlines() if ln.startswith("event: ")]
    if status != 200 or names[-1:] != ["done"]:
        failures.append(f"stream: status {status}, last event {names[-1:]}")
    return failures


if __name__ == "__main__":
    base = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ATLAS_API_URL", "http://localhost:8000")).rstrip("/")
    keys = json.loads((Path(os.environ.get("ATLAS_STATE_DIR", ".atlas")) / "staging_keys.json").read_text())
    failures = staging_checks(base, keys)
    print("\n".join(failures) or "staging checks OK")
    if "--replay" in sys.argv and not failures:
        from scripts.replay_traffic import replay_traffic      # Day 86
        n = int(sys.argv[sys.argv.index("--replay") + 1])
        print(replay_traffic(base, keys=keys, n=n, rps=1.0))   # 600 requests ~ 10 minutes
    sys.exit(1 if failures else 0)
