# scripts/smoke_test.py: R5's post-deploy smoke test, on Day 77's probes and Day 82's /healthz release id:
# three requests, exit code 1 on any failure. Stdlib only.
# Run: python -m scripts.smoke_test http://localhost:8000     Env: ATLAS_SMOKE_KEY (optional bearer token)
# Needs the API running (compose stack or a deploy); without one it reports FAILED, by design.
import json
import os
import sys
import urllib.request

CANARY = "How do I configure the Redis broker?"

def _call(url: str, payload: dict | None, api_key: str | None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    with urllib.request.urlopen(req, timeout=30) as resp:    # raises HTTPError on 4xx/5xx
        return json.load(resp)

def smoke(base_url: str, *, api_key: str | None = None) -> bool:
    base = base_url.rstrip("/")
    try:
        health = _call(f"{base}/healthz", None, api_key)
        _call(f"{base}/readyz", None, api_key)
        body = _call(f"{base}/v1/ask", {"question": CANARY}, api_key)
    except OSError as err:                  # URLError, HTTPError and timeouts are all OSErrors
        print(f"smoke FAILED: {err}")
        return False
    nested = body.get("answer")             # R5's AskResponse nests citations under "answer"
    cites = body.get("citations") or (nested.get("citations") if isinstance(nested, dict) else None)
    if not cites:
        print(f"smoke FAILED: canary answer has no citations: {body}")
        return False
    print(f"smoke OK release={health.get('release', '?')[:7]} citations={len(cites)}")
    return True

if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ATLAS_API_URL", "http://localhost:8000")
    sys.exit(0 if smoke(url, api_key=os.environ.get("ATLAS_SMOKE_KEY")) else 1)
