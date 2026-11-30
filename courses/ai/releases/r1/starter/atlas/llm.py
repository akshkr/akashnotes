# atlas/llm.py: Day 12's call log + Day 18's cache-aware cost, plus today's async client and
# SDK-retry counter. Install: uv add "openai>=3.46,<4" · Env: OPENAI_API_KEY (real clients only).
# Importing this module never builds a client or calls the API.
import json
import logging
import statistics
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from openai import AsyncOpenAI

from atlas.config import LOG_DIR, PRICES_PER_1M


def make_aclient(*, timeout: float = 30.0, max_retries: int = 3) -> AsyncOpenAI:
    """One client per run, shared by every task: it owns the connection pool."""
    return AsyncOpenAI(timeout=timeout, max_retries=max_retries)


def cost_from_usage(usage, model: str) -> float:
    """USD for one response (Day 18). Each input token is billed once: plain, cache read or write."""
    key = max((k for k in PRICES_PER_1M if model.startswith(k)), key=len, default=None)
    if key is None:                               # a silent $0 is how budgets get blown (Day 12)
        raise KeyError(f"no price for {model!r}; add it to PRICES_PER_1M")
    p, d = PRICES_PER_1M[key], usage.input_tokens_details
    cached, written = d.cached_tokens or 0, d.cache_write_tokens or 0   # writes at the 30m rate
    plain = usage.input_tokens - cached - written
    return (plain * p["input"] + cached * p["cached_input"] + written * p["cache_write_30m"]
            + usage.output_tokens * p["output"]) / 1_000_000

@dataclass
class CostTracker:
    """Day 18's tracker, trimmed (same record() keywords). Safe to share between tasks: record() never awaits."""
    calls: int = 0
    total_usd: float = 0.0
    input_tokens: int = 0
    cached_tokens: int = 0

    def record(self, response, *, label: str = "", latency_s: float | None = None) -> float:
        u = response.usage                      # label/latency_s are accepted, as on Days 12 and 18, but unused here
        cost = cost_from_usage(u, response.model)
        self.calls, self.total_usd = self.calls + 1, self.total_usd + cost
        self.input_tokens += u.input_tokens
        self.cached_tokens += u.input_tokens_details.cached_tokens or 0
        return cost

    @property
    def cache_hit_rate(self) -> float:
        return self.cached_tokens / self.input_tokens if self.input_tokens else 0.0


tracker = CostTracker()       # one per process, as on Day 12


def percentile(xs: list[float], q: int) -> float:
    """Day 18's p50/p95 (inclusive quantiles). With fewer than two points, return what you have."""
    if len(xs) < 2:
        return xs[0] if xs else 0.0
    return statistics.quantiles(xs, n=100, method="inclusive")[q - 1]


def log_call(response, *, label: str, latency_s: float, cost_usd: float, extra: dict | None = None) -> None:
    """Day 12's call log: one JSON line per call. No prompt text, no keys."""
    row = {"ts": round(time.time(), 3), "label": label, "model": response.model, "id": response.id,
           "status": response.status, "in": response.usage.input_tokens,
           "out": response.usage.output_tokens, "latency_s": round(latency_s, 3),
           "cost_usd": round(cost_usd, 8), **(extra or {})}
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (LOG_DIR / "calls.jsonl").open("a", encoding="utf-8") as f:   # tiny sync write: fine here
        f.write(json.dumps(row) + "\n")

class RetryCounter(logging.Handler):
    """Counts retries the SDK performs for you (429, 5xx, timeouts). They never reach your code."""

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        if record.getMessage().startswith("Retrying request"):     # openai 3.46 _base_client.py
            self.count += 1


@contextmanager
def count_sdk_retries() -> Iterator[RetryCounter]:
    sdk_log = logging.getLogger("openai._base_client")
    counter, old_level = RetryCounter(), sdk_log.level
    sdk_log.setLevel(logging.INFO)               # the SDK logs each retry at INFO
    sdk_log.addHandler(counter)
    try:
        yield counter
    finally:
        sdk_log.removeHandler(counter)
        sdk_log.setLevel(old_level)
