# atlas/llm.py: Days 12, 18 and 22 (compact). Importing it never builds a client or needs a key.
# Install: uv add "openai>=3.46,<4" · Env: OPENAI_API_KEY (only when a call is made)
import statistics
import threading
from functools import lru_cache

from openai import OpenAI

from atlas.config import PRICES_PER_1M


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    """One client per process, built on first use. It owns the connection pool and is thread-safe."""
    return OpenAI(timeout=60, max_retries=3)


def cost_from_usage(usage, model: str) -> float:
    """Day 18: each input token is billed once, as plain input, a cache read or a cache write."""
    key = max((k for k in PRICES_PER_1M if model.startswith(k)), key=len, default=None)
    if key is None:                                     # a silent $0 is how budgets get blown
        raise KeyError(f"no price for {model!r}; add it to PRICES_PER_1M")
    p, d = PRICES_PER_1M[key], usage.input_tokens_details
    cached, written = d.cached_tokens or 0, d.cache_write_tokens or 0
    plain = usage.input_tokens - cached - written
    return (plain * p["input"] + cached * p["cached_input"] + written * p["cache_write_30m"]
            + usage.output_tokens * p["output"]) / 1_000_000


class CostTracker:
    """Day 12's tracker, trimmed. Locked, because the UI and the eval runner record from threads."""

    def __init__(self) -> None:
        self.calls, self.total_usd, self._lock = 0, 0.0, threading.Lock()

    def record(self, response, *, label: str = "") -> float:
        cost = cost_from_usage(response.usage, response.model)
        with self._lock:
            self.calls, self.total_usd = self.calls + 1, self.total_usd + cost
        return cost


tracker = CostTracker()           # generation spend: answers, query rewrites, LLM reranking


def percentile(xs: list[float], q: int) -> float:
    """Day 18's p50/p95 (inclusive quantiles). With fewer than two points, return what you have."""
    if len(xs) < 2:
        return xs[0] if xs else 0.0
    return statistics.quantiles(xs, n=100, method="inclusive")[q - 1]


if __name__ == "__main__":        # offline check of the price math, $0
    from types import SimpleNamespace as NS
    usage = NS(input_tokens=3_600, output_tokens=400,
               input_tokens_details=NS(cached_tokens=0, cache_write_tokens=0))
    print(f"one answer ≈ ${cost_from_usage(usage, 'gpt-6-luna'):.5f} · "
          f"p95 of [1, 2, 3, 10] = {percentile([1, 2, 3, 10], 95):.2f}")
