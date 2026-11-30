# tests/test_slo.py: SLO and cost math on a hand-made event log. No key, no services.
# Run: uv run pytest tests/test_slo.py -q
from __future__ import annotations

import math
import time

import pytest

from atlas.monitoring import EventLog, RequestEvent
from atlas.slo import SLOS, budget_minutes, cost_per_request, slo_report
from scripts.load_test import tpm_needed


def ev(i: int, *, status: int = 200, ms: float = 900.0, cached: bool = False) -> RequestEvent:
    return RequestEvent(request_id=f"r{i}", ts=time.time() - 60, tenant_id="acme", route="ask",
                        model="gpt-6-luna", status=status, latency_ms=ms,
                        cost_usd=0.0 if cached else 0.0005, cached=cached)


@pytest.fixture
def log(tmp_path) -> EventLog:
    log = EventLog(tmp_path / "events.db")
    for i in range(200):              # r0, r1 are 5xx; every 20th is slow; every 4th is a cache hit
        log.record(ev(i, status=503 if i < 2 else 200, ms=6_000 if i % 20 == 0 else 900, cached=i % 4 == 0))
    return log


def by_name(log: EventLog) -> dict:
    return {r.name: r for r in slo_report(log, 1)}

def test_1_tpm_by_hand():
    assert tpm_needed(3_500, 400, 2) == 468_000
    assert tpm_needed(3_500, 400, 2, cache_hit_rate=0.3) == 327_600


def test_2_availability_budget_is_overspent(log):
    a = by_name(log)["availability"]
    assert (a.actual, a.n) == (0.99, 200)            # 2 of 200 failed
    assert a.budget_left == -1.0                      # 1 failure allowed, 2 used: missed


def test_3_latency_counts_only_successful_asks(log):
    lat = by_name(log)["ask_latency"]
    assert lat.n == 198 and lat.actual == pytest.approx(189 / 198, abs=1e-4)   # 9 slow 200s


def test_4_no_data_is_nan_not_100_percent(log):
    ttft = by_name(log)["ttft"]
    assert ttft.n == 0 and math.isnan(ttft.actual)
    assert budget_minutes(SLOS[0]) == pytest.approx(216.0)


def test_5_cache_hits_cost_zero_and_are_attributed(log):
    c = cost_per_request(log)["ask"]
    assert c["n"] == 198 and c["cache_hit"] == pytest.approx(49 / 198)
    assert c["saved_usd"] == pytest.approx(49 * 0.0005) and c["p95"] == 0.0005
