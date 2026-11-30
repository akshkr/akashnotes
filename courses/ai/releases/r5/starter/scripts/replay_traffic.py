# scripts/replay_traffic.py: Day 86's replay of a seeded mix of Orbit questions against an Atlas API.
# Stdlib only. Env: ORBIT_DATA, ATLAS_REPLAY_KEYS. Needs the API running. Reused by Days 89 and 90's scripts.
# Run: ATLAS_REPLAY_KEYS='{"acme": "atk_...", "zephyr": "atk_..."}' python -m scripts.replay_traffic --url http://localhost:8000
from __future__ import annotations

import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
Send = Callable[[str, dict, dict], tuple[int, dict]]        # (path, json body, headers) -> (status, body)


@dataclass
class ReplayReport:
    sent: int
    ok: int
    errors: int
    p50_ms: float
    p95_ms: float


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def build_workload(n: int, seed: int = 0) -> list[str]:
    rng = random.Random(seed)
    pools = [[r["question"] for r in _jsonl(DATA_DIR / "eval/qa_gold.jsonl")],
             [r["query"] for r in _jsonl(DATA_DIR / "eval/retrieval_queries.jsonl")],
             [r["title"] for r in _jsonl(DATA_DIR / "issues/issues.jsonl")]]
    return [rng.choice(rng.choices(pools, weights=[0.5, 0.3, 0.2])[0]) for _ in range(n)]

def http_send(base_url: str, timeout: float = 30) -> Send:
    def send(path: str, body: dict, headers: dict) -> tuple[int, dict]:
        req = urllib.request.Request(base_url.rstrip("/") + path, json.dumps(body).encode(),
                                     {"content-type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            return e.code, {}
        except OSError:                                   # refused, reset, timed out
            return 599, {}
    return send


def replay_traffic(base_url: str, *, keys: dict[str, str], n: int, rps: float, seed: int = 0,
                   send: Send | None = None, sleep: Callable[[float], None] = time.sleep, workers: int = 8,
                   on_result: Callable[[str, str, str, int, dict], None] | None = None) -> ReplayReport:
    """keys maps tenant -> API key. Requests go out at `rps`, as one of 20 users per tenant."""
    send, rng = send or http_send(base_url), random.Random(seed)
    plan = [(q, rng.choice(sorted(keys)), f"user-{rng.randrange(20)}") for q in build_workload(n, seed)]
    lat: list[float] = []
    statuses: list[int] = []

    def one(q: str, tenant: str, user: str) -> None:
        t0 = time.perf_counter()
        status, body = send("/v1/ask", {"question": q}, {"authorization": f"Bearer {keys[tenant]}", "x-user-id": user})
        lat.append((time.perf_counter() - t0) * 1000)
        statuses.append(status)
        if on_result:
            on_result(q, tenant, user, status, body)

    with ThreadPoolExecutor(workers) as pool:
        futures = []
        for job in plan:
            futures.append(pool.submit(one, *job))
            if workers == 1:
                futures[-1].result()              # serial mode keeps a simulated clock in step
            sleep(1 / rps)
        for f in futures:
            f.result()                            # surface exceptions from worker threads
    ok, s = sum(200 <= c < 300 for c in statuses), sorted(lat)
    p = lambda q: round(s[max(0, math.ceil(q / 100 * len(s)) - 1)], 1) if s else math.nan
    return ReplayReport(len(plan), ok, len(plan) - ok, p(50), p(95))

if __name__ == "__main__":
    url = sys.argv[sys.argv.index("--url") + 1] if "--url" in sys.argv else os.environ.get("ATLAS_API_URL", "http://localhost:8000")
    print(replay_traffic(url, keys=json.loads(os.environ["ATLAS_REPLAY_KEYS"]), n=200, rps=2.0))
