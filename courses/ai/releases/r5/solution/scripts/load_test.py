# scripts/load_test.py: capacity math + an open-loop load generator for any Atlas-shaped API.
# Install: uv add httpx2 fastapi   (httpx2 also arrives with openai>=3)   Env: ATLAS_LOAD_KEYS, ORBIT_DATA
# Run: uv run python -m scripts.load_test --url https://staging.example --rps 0.2,0.5,1,2 --max-usd 0.50
# No --url: an offline demo against a toy in-process server. Day 93 reuses this file for self-hosted models.
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx2


def tpm_needed(input_tokens: int, output_tokens: int, rps: float, cache_hit_rate: float = 0.0) -> int:
    """Tokens per minute the provider must accept. Cache hits never reach the model."""
    return math.ceil((input_tokens + output_tokens) * rps * 60 * (1 - cache_hit_rate))


def limiter_rate(tpm_limit: int, headroom: float = 0.8) -> float:
    """Tokens per second for Day 84's TPM TokenBucket: aim at 80% of the limit, not 100%."""
    return tpm_limit * headroom / 60


def pct(xs: list[float], q: float) -> float:
    """Nearest rank, the same rule as Day 86's pct(). Local copy: this file runs alone on the load box."""
    s = sorted(xs)
    return round(s[max(0, math.ceil(q / 100 * len(s)) - 1)], 1) if s else math.nan

@dataclass
class LoadReport:                  # field names are stable: Day 93 and launch_report.py read them
    rps_target: float
    rps_achieved: float
    n: int
    p50_ms: float
    p95_ms: float
    p99_ms: float
    ttft_p95_ms: float
    error_rate: float              # 5xx and transport errors: the outage column
    own_429_rate: float            # Atlas's limiter or quota said no (Day 83): a setting, not an outage
    provider_429_rate: float       # the provider pushed back and Atlas absorbed it (fallback/degraded, Day 84)
    tokens_per_min: float          # real usage from response bodies; cache hits add 0
    cost_usd: float
    aborted: int = 0               # arrivals never sent because the cost cap tripped


@dataclass
class Shot:                        # one request's outcome
    latency_ms: float
    status: int
    ttft_ms: float | None = None
    tokens: int = 0
    cost: float = 0.0
    absorbed: bool = False


@dataclass
class Spend:                       # shared by every step, so --max-usd caps the whole run
    usd: float = 0.0

async def shoot(client: httpx2.AsyncClient, path: str, body: dict, key: str, scheduled: float) -> Shot:
    """Time from the SCHEDULED send, not the actual one: if the generator fell behind, a user still waited."""
    headers, first, data = {"Authorization": f"Bearer {key}"}, None, {}
    try:
        if path.endswith("/stream"):
            async with client.stream("POST", path, json=body, headers=headers) as r:
                status, event = r.status_code, ""
                async for line in r.aiter_lines():
                    if line.startswith("event: "):
                        event = line.removeprefix("event: ")
                        first = first or (time.perf_counter() if event == "token" else None)
                    elif line.startswith("data: ") and event == "final":
                        data = json.loads(line.removeprefix("data: "))
        else:
            r = await client.post(path, json=body, headers=headers)
            status = r.status_code
            data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    except httpx2.TransportError:                      # refused, reset, timed out
        status = 599
    usage = data.get("usage") or {}
    return Shot((time.perf_counter() - scheduled) * 1000, status,
                ttft_ms=(first - scheduled) * 1000 if first else None,
                tokens=usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
                cost=usage.get("cost_usd", 0.0), absorbed=bool(data.get("fallback") or data.get("degraded")))

def summarize(rps: float, shots: list[Shot], elapsed_s: float,
              aborted: int) -> LoadReport:
    """One step's LoadReport: latency of answers (200s) only, and the
    three failure kinds kept apart."""
    n = len(shots)

    def share(test) -> float:
        # a share of every shot sent, not only of the answers
        return round(sum(map(test, shots)) / n, 4) if n else math.nan

    ok = [s for s in shots if s.status == 200]    # answers, not fast 429s
    lat = [s.latency_ms for s in ok]
    ttft = [s.ttft_ms for s in ok if s.ttft_ms is not None]
    tokens = sum(s.tokens for s in shots)
    return LoadReport(
        rps_target=rps,
        rps_achieved=round(n / elapsed_s, 2),
        n=n,
        p50_ms=pct(lat, 50),
        p95_ms=pct(lat, 95),
        p99_ms=pct(lat, 99),
        ttft_p95_ms=pct(ttft, 95),
        error_rate=share(lambda s: s.status >= 500),    # 599: dropped
        own_429_rate=share(lambda s: s.status == 429),
        provider_429_rate=share(lambda s: s.absorbed),  # fallback, degraded
        tokens_per_min=round(tokens * 60 / elapsed_s),
        cost_usd=round(sum(s.cost for s in shots), 4),
        aborted=aborted,
    )


async def run_step(client: httpx2.AsyncClient, plan: list[tuple[str, dict, str]], rps: float, step_s: int,
                   spend: Spend, max_usd: float, rng: random.Random) -> LoadReport:
    """Open loop: arrival times are drawn up front (Poisson, mean gap 1/rps) and never wait for replies."""
    start, t, tasks, aborted = time.perf_counter(), 0.0, [], 0
    for path, body, key in plan:
        t += rng.expovariate(rps)
        if t >= step_s:
            break
        if spend.usd >= max_usd:                       # checked on finished requests: leave headroom
            aborted += 1
            continue
        await asyncio.sleep(max(0.0, start + t - time.perf_counter()))
        task = asyncio.create_task(shoot(client, path, body, key, start + t))
        task.add_done_callback(lambda f: setattr(spend, "usd", spend.usd + f.result().cost))
        tasks.append(task)
    shots = await asyncio.gather(*tasks)
    return summarize(rps, list(shots), time.perf_counter() - start, aborted)

MIX = [("/v1/ask", 0.85), ("/v1/ask/stream", 0.15)]   # ask-heavy like Day 86's replay; streams measure TTFT


async def load_test(base_url: str, *, keys: dict[str, str], rps_steps: list[float], step_s: int = 60,
                    max_usd: float = 0.5, seed: int = 0, questions: list[str] | None = None,
                    mix: list[tuple[str, float]] = MIX,
                    transport: httpx2.AsyncBaseTransport | None = None) -> list[LoadReport]:
    """One LoadReport per step. Stops early once real spend reaches max_usd."""
    if questions is None:
        from scripts.replay_traffic import build_workload   # Day 86's seeded Orbit mix (needs ORBIT_DATA)
        questions = build_workload(500, seed)
    rng, spend, reports, tenants = random.Random(seed), Spend(), [], sorted(keys)
    limits = httpx2.Limits(max_connections=2_000, max_keepalive_connections=200)   # never queue client-side
    async with httpx2.AsyncClient(base_url=base_url, timeout=60.0, limits=limits, transport=transport) as client:
        for rps in rps_steps:
            plan = [(rng.choices([p for p, _ in mix], [w for _, w in mix])[0],
                     {"question": rng.choice(questions)}, keys[rng.choice(tenants)])
                    for _ in range(int(rps * step_s * 2) + 10)]
            reports.append(await run_step(client, plan, rps, step_s, spend, max_usd, rng))
            if spend.usd >= max_usd:
                print(f"cost cap reached: ${spend.usd:.2f} of ${max_usd:.2f}; later steps skipped")
                break
    return reports

def print_table(reports: list[LoadReport]) -> None:
    print(f"{'rps':>5} {'got':>6} {'n':>5} {'p50 ms':>7} {'p95 ms':>7} {'ttft95':>7} {'5xx':>5} "
          f"{'own429':>6} {'absorb':>6} {'TPM':>9} {'$':>7}")
    for r in reports:
        print(f"{r.rps_target:5g} {r.rps_achieved:6.1f} {r.n:5} {r.p50_ms:7.0f} {r.p95_ms:7.0f} {r.ttft_p95_ms:7.0f} "
              f"{r.error_rate:5.1%} {r.own_429_rate:6.1%} {r.provider_429_rate:6.1%} {r.tokens_per_min:9,.0f} "
              f"{r.cost_usd:7.4f}")


def toy_api(slots: int = 4, service_s: float = 0.05):
    """Offline stand-in that serves `slots` requests at a time: capacity = 4 / 0.05 s = 80 requests/s."""
    from fastapi import FastAPI
    app, gate = FastAPI(), asyncio.Semaphore(slots)

    @app.post("/v1/ask")
    async def ask(body: dict) -> dict:
        async with gate:                               # arrivals beyond capacity wait here, like a busy worker
            await asyncio.sleep(service_s)
        return {"usage": {"input_tokens": 3_500, "output_tokens": 400, "cost_usd": 0.00055}}
    return app

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Open-loop load test for the Atlas API")
    ap.add_argument("--url", help="API base URL; omit for the offline toy demo")
    ap.add_argument("--rps", default="0.2,0.5,1,2", help="comma-separated arrival rates, one step each")
    ap.add_argument("--step-s", type=int, default=60)
    ap.add_argument("--max-usd", type=float, default=0.50)
    ap.add_argument("--out", default="results/load.json")
    a = ap.parse_args()
    print(f"needed at 2 rps: {tpm_needed(3_500, 400, 2):,} TPM; with 30% cache hits: "
          f"{tpm_needed(3_500, 400, 2, 0.3):,}; bucket at 80% of an example 500,000 TPM limit: "
          f"{limiter_rate(500_000):,.0f} tokens/s")
    if a.url:
        keys = json.loads(os.environ["ATLAS_LOAD_KEYS"])        # {"loadtest": "atk_..."}: never in argv
        reports = asyncio.run(load_test(a.url, keys=keys, rps_steps=[float(x) for x in a.rps.split(",")],
                                        step_s=a.step_s, max_usd=a.max_usd))
    else:
        toy = httpx2.ASGITransport(app=toy_api())             # same process: fine for a demo, never for a test
        reports = asyncio.run(load_test("http://toy", keys={"demo": "k"}, rps_steps=[20, 60, 100], step_s=3,
                                        max_usd=5.0, questions=["How do retries back off?"],
                                        mix=[("/v1/ask", 1.0)], transport=toy))
    print_table(reports)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps([asdict(r) for r in reports], indent=1))
