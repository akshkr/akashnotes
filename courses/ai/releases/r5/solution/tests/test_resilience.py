# tests/test_resilience.py: Day 84's breaker, retry, fallback and degraded-mode tests. No key, no services.
# Run: uv run pytest tests/test_resilience.py -q
import asyncio

import openai
import pytest

from atlas.resilience import (AllModelsUnavailable, CircuitBreaker, CircuitState, FakeAsyncClient,
                             FaultInjector, ResilientLLM, RetryPolicy, backoff_s, degraded_answer,
                             fake_error, keyword_search, load_chunks, retry_after_s)

FAST = RetryPolicy(max_attempts=3, base_s=0.001, cap_s=0.01)


def make(rates: dict | None = None, down: set = frozenset()) -> tuple[FakeAsyncClient, ResilientLLM]:
    fake = FakeAsyncClient(FaultInjector(rates or {}, down=set(down)), latency_s=0)
    return fake, ResilientLLM(fake, ["primary", "backup"], policy=FAST, failure_threshold=3)


def test_breaker_opens_and_stops_traffic():
    fake, llm = make(down={"primary"})
    for _ in range(5):
        asyncio.run(llm.create(input="q"))
    assert llm.breakers["primary"].state is CircuitState.OPEN
    assert fake.calls["primary"] == 3              # all three during request 1; later requests skip it


def test_half_open_allows_exactly_one_probe():
    now = [0.0]
    breaker = CircuitBreaker("m", failure_threshold=1, reset_after_s=10, clock=lambda: now[0])
    breaker.allow(); breaker.record_failure()
    now[0] = 10
    assert [breaker.allow() for _ in range(3)] == [True, False, False]


def test_no_retry_and_no_breaker_trip_on_400():
    fake, llm = make(rates={"400": 1.0})
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.create(input="q"))
    assert fake.calls == {"primary": 1} and llm.breakers["primary"].state is CircuitState.CLOSED


def test_retry_after_is_honoured():
    exc = fake_error(429, "slow_down", retry_after="2")
    assert retry_after_s(exc) == 2.0
    assert 2.0 <= backoff_s(1, FAST, retry_after_s(exc)) <= 2.0 + FAST.base_s


def test_fallback_is_used_and_labelled():
    _, llm = make(down={"primary"})
    _, meta = asyncio.run(llm.create(input="q"))
    assert meta.model == "backup" and meta.fallback and not meta.degraded


def test_degraded_when_everything_is_down():
    _, llm = make(down={"primary", "backup"})
    with pytest.raises(AllModelsUnavailable):
        asyncio.run(llm.create(input="q"))
    answer = degraded_answer("How do leases work?", keyword_search("How do leases work?", load_chunks()))
    assert answer.degraded and answer.citations
