# tests/test_load.py: Day 90's load-test summary on hand-made shots, then one short open-loop run
# against the toy server. No key, no services. Run: uv run pytest tests/test_load.py -q
from __future__ import annotations

import asyncio
import math

import httpx2
import pytest

from scripts.load_test import Shot, load_test, summarize, toy_api


def test_1_summary_keeps_the_three_failure_kinds_apart():
    answers = [Shot(100.0 * i, 200, ttft_ms=50.0 * i, tokens=1_000, cost=0.001) for i in range(1, 11)]
    shots = answers + [Shot(2_000.0, 200, tokens=4_000, cost=0.01, absorbed=True),   # a fallback answer
                       Shot(5.0, 429), Shot(30_000.0, 503), Shot(60_000.0, 599)]     # own 429, 5xx, dropped
    r = summarize(2.0, shots, elapsed_s=7.0, aborted=3)
    assert (r.rps_target, r.rps_achieved, r.n, r.aborted) == (2.0, 2.0, 14, 3)
    assert (r.p50_ms, r.p95_ms, r.p99_ms, r.ttft_p95_ms) == (600.0, 2_000.0, 2_000.0, 500.0)  # 200s only
    assert (r.error_rate, r.own_429_rate, r.provider_429_rate) == (0.1429, 0.0714, 0.0714)
    assert (r.tokens_per_min, r.cost_usd) == (120_000, 0.02)    # 14,000 tokens in 7 s


def test_2_no_answers_is_nan_not_zero():
    r = summarize(1.0, [Shot(3.0, 429)] * 4, elapsed_s=2.0, aborted=0)
    assert math.isnan(r.p95_ms) and r.own_429_rate == 1.0


def test_3_open_loop_run_against_the_toy_server():
    toy = httpx2.ASGITransport(app=toy_api())               # capacity 80 requests/s; 40/s stays under it
    [r] = asyncio.run(load_test("http://toy", keys={"demo": "k"}, rps_steps=[40], step_s=1, max_usd=5.0,
                                questions=["How do retries back off?"], mix=[("/v1/ask", 1.0)], transport=toy))
    assert r.n > 20 and r.error_rate == 0 and r.own_429_rate == 0 and r.aborted == 0
    assert r.p50_ms >= 40                                   # never faster than the toy's 50 ms service time
    assert r.cost_usd == pytest.approx(r.n * 0.00055, abs=1e-4)
