# atlas/resilience.py: retries, breakers, rate limits, fallbacks and chaos tools (Day 84).
# Install: uv add "openai>=3.46,<4" pydantic    Env (optional): ATLAS_MODEL, ATLAS_FALLBACK_MODELS, ORBIT_DATA
# Services: none. The demo at the bottom runs offline against FakeAsyncClient.
from __future__ import annotations

import asyncio
import email.utils
import enum
import json
import os
import random
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Sequence

import httpx2
import openai
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
# Settings.fallback_models (atlas/config.py) reads this env var too: comma-separated, same provider by default
FALLBACK_MODELS = tuple(m for m in os.environ.get("ATLAS_FALLBACK_MODELS", "gpt-6.1-terra").split(",") if m)
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
# 429s about money, not load (error-codes guide): retrying can't fix them
BILLING_CODES = {"insufficient_quota", "credit_balance_exhausted", "organization_spend_limit_exceeded",
                 "project_spend_limit_exceeded", "organization_usage_limit_exceeded"}


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 4          # per model, counting the first try
    base_s: float = 0.5
    cap_s: float = 8.0
    honor_retry_after: bool = True
    max_wait_s: float = 20.0       # longest single sleep a user-facing call accepts; beyond it, fall back

def is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (openai.APIConnectionError, TimeoutError)):   # APITimeoutError is a subclass
        return True
    if isinstance(exc, openai.APIStatusError):
        if exc.code in BILLING_CODES or exc.type == "insufficient_quota":
            return False                                             # billing: alert, don't retry
        return exc.status_code in (408, 409, 429) or exc.status_code >= 500
    return False


def retry_after_s(exc: BaseException) -> float | None:
    """The server's wait hint in seconds: retry-after-ms, then retry-after (seconds or an HTTP date)."""
    if not isinstance(exc, openai.APIStatusError):
        return None
    headers = exc.response.headers
    for name, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        try:
            return max(0.0, float(headers[name]) * scale)
        except (KeyError, ValueError):
            continue
    try:
        return max(0.0, email.utils.parsedate_to_datetime(headers["retry-after"]).timestamp() - time.time())
    except (KeyError, TypeError, ValueError):
        return None


def backoff_s(attempt: int, policy: RetryPolicy, retry_after: float | None = None) -> float:
    if retry_after is not None and policy.honor_retry_after:
        return retry_after + random.uniform(0, policy.base_s)       # a minimum, plus a little spread
    return random.uniform(0, min(policy.cap_s, policy.base_s * 2 ** (attempt - 1)))   # full jitter


def fake_error(status: int, code: str, *, retry_after: str | None = None,
               type_: str = "rate_limit_error") -> openai.APIStatusError:
    """The exception the SDK would raise for this status, for tests and chaos runs."""
    cls = {400: openai.BadRequestError, 429: openai.RateLimitError}.get(
        status, openai.InternalServerError if status >= 500 else openai.APIStatusError)
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    response = httpx2.Response(status, headers={"retry-after": retry_after} if retry_after else {}, request=request)
    return cls(f"Error code: {status} - {code}", response=response, body={"code": code, "type": type_})


class CircuitState(enum.Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Per-model fuse. Methods never await, so under asyncio each call is atomic (add a Lock for threads)."""

    def __init__(self, name: str, failure_threshold: int = 5, reset_after_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.name, self.failure_threshold, self.reset_after_s, self.clock = name, failure_threshold, reset_after_s, clock
        self.state, self.failures, self.opened_at = CircuitState.CLOSED, 0, 0.0
        self._probe_at: float | None = None          # when the half-open probe went out

    def allow(self) -> bool:
        if self.state is CircuitState.OPEN and self.clock() - self.opened_at >= self.reset_after_s:
            self._set_state(CircuitState.HALF_OPEN)
        if self.state is CircuitState.HALF_OPEN:
            # one probe at a time; a probe lost to a crash or cancel expires after reset_after_s
            if self._probe_at is not None and self.clock() - self._probe_at < self.reset_after_s:
                return False
            self._probe_at = self.clock()
            return True
        return self.state is CircuitState.CLOSED

    def record_success(self) -> None:
        self.failures, self._probe_at = 0, None
        if self.state is not CircuitState.CLOSED:
            self._set_state(CircuitState.CLOSED)

    def record_failure(self) -> None:                # call it ONLY for retryable failures
        self.failures, self._probe_at = self.failures + 1, None
        if self.state is CircuitState.HALF_OPEN or self.failures >= self.failure_threshold:
            self.opened_at = self.clock()
            if self.state is not CircuitState.OPEN:
                self._set_state(CircuitState.OPEN)

    def _set_state(self, new: CircuitState) -> None:   # one place to hook logs and metrics
        self.state = new

class TokenBucket:
    """Refills at rate_per_s up to capacity; each call spends from it. One for RPM, one for TPM."""

    def __init__(self, rate_per_s: float, capacity: float) -> None:
        self.rate, self.capacity = rate_per_s, capacity
        self.tokens, self.updated = capacity, time.monotonic()
        self._lock = asyncio.Lock()                  # waiters queue in order instead of racing

    def _refill(self) -> None:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now

    async def acquire(self, amount: float = 1) -> None:
        if amount > self.capacity:
            raise ValueError(f"call needs {amount:.0f} but the bucket only holds {self.capacity:.0f}")
        async with self._lock:
            self._refill()
            while self.tokens < amount:
                await asyncio.sleep((amount - self.tokens) / self.rate)
                self._refill()
            self.tokens -= amount


def estimate_tokens(kwargs: dict[str, Any]) -> int:
    """Rough TPM charge: ~4 characters per input token plus the whole output ceiling."""
    text = json.dumps(kwargs.get("input", "")) + str(kwargs.get("instructions") or "")
    return len(text) // 4 + int(kwargs.get("max_output_tokens") or 1_000)


@dataclass
class CallMeta:
    model: str
    attempts: int
    fallback: bool
    degraded: bool
    latency_ms: float


class AllModelsUnavailable(RuntimeError):
    """Every model was skipped (open breaker) or ran out of attempts: switch to a degraded mode."""

    def __init__(self, models: Sequence[str], attempts: int) -> None:
        super().__init__(f"no model available after {attempts} attempts: {', '.join(models)}")
        self.attempts = attempts


class _ModelPool:
    """Per-model breakers, rate limits and counters, plus the hooks subclasses override."""

    def __init__(self, client: Any, models: Sequence[str], *, policy: RetryPolicy | None = None,
                 rpm: TokenBucket | None = None, tpm: TokenBucket | None = None,
                 failure_threshold: int = 5, reset_after_s: float = 30.0) -> None:
        self._api = client                   # the real async client (max_retries=0) in prod, a fake in tests
        self.models, self.policy = list(models), policy or RetryPolicy()
        self.rpm, self.tpm = rpm, tpm
        self.breakers = {m: CircuitBreaker(m, failure_threshold, reset_after_s) for m in self.models}
        self.upstream_calls = self.retries = 0

    async def _throttle(self, kwargs: dict[str, Any]) -> None:
        if self.rpm:
            await self.rpm.acquire(1)
        if self.tpm:
            await self.tpm.acquire(estimate_tokens(kwargs))

    async def _call_upstream(self, model: str, kwargs: dict[str, Any], is_retry: bool) -> Any:
        self.upstream_calls += 1
        self.retries += is_retry
        return await self._api.responses.create(model=model, **kwargs)

    def _allow_retry(self) -> bool:          # hook: a retry budget plugs in here
        return True

class ResilientLLM(_ModelPool):
    async def create(self, **kwargs: Any) -> tuple[Any, CallMeta]:
        """responses.create with retries, breakers and fallbacks. Not for streams: it never passes stream=True."""
        start, attempts, last = time.perf_counter(), 0, None
        for i, model in enumerate(self.models):
            breaker = self.breakers[model]
            for attempt in range(1, self.policy.max_attempts + 1):
                # check the budget BEFORE allow(): allow() may hand out the single half-open probe
                if (attempt > 1 and not self._allow_retry()) or not breaker.allow():
                    break                                       # open fuse or no budget: next model
                await self._throttle(kwargs)
                attempts += 1
                try:
                    resp = await self._call_upstream(model, kwargs, is_retry=attempt > 1)
                except Exception as exc:
                    if not is_retryable(exc):
                        breaker.record_success()                # the server answered; the request is the problem
                        raise
                    breaker.record_failure()
                    last = exc
                    wait = backoff_s(attempt, self.policy, retry_after_s(exc))
                    if (breaker.state is CircuitState.OPEN or attempt == self.policy.max_attempts
                            or wait > self.policy.max_wait_s):
                        break                                   # don't sleep for nothing: next model now
                    await asyncio.sleep(wait)
                    continue
                breaker.record_success()
                ms = round((time.perf_counter() - start) * 1000, 1)
                return resp, CallMeta(model, attempts, fallback=i > 0, degraded=False, latency_ms=ms)
        raise AllModelsUnavailable(self.models, attempts) from last

class FaultInjector:
    """Seeded fault plan, e.g. {"429": 0.3, "503": 0.2, "timeout": 0.1}. Models in `down` always 503."""
    CODES = {"429": "slow_down", "503": "server_is_overloaded", "500": "server_error", "400": "invalid_value"}

    def __init__(self, rates: dict[str, float], *, seed: int = 0, down: set[str] = frozenset()) -> None:
        self.rates, self.down, self.rng = rates, set(down), random.Random(seed)

    def pick(self, model: str) -> BaseException | None:
        if model in self.down:
            return fake_error(503, "server_is_overloaded", type_="service_unavailable_error")
        roll = self.rng.random()
        for kind, rate in self.rates.items():
            if roll < rate:
                if kind == "timeout":
                    return openai.APITimeoutError(request=httpx2.Request("POST", "https://api.openai.com/v1/responses"))
                return fake_error(int(kind), self.CODES.get(kind, "error"), retry_after="0.05" if kind == "429" else None)
            roll -= rate
        return None


class FakeAsyncClient:
    """Same call shape as the async OpenAI client's responses.create, offline; counts calls per model."""

    def __init__(self, faults: FaultInjector, latency_s: float = 0.01) -> None:
        self.faults, self.latency_s, self.calls = faults, latency_s, Counter()
        self.responses = self                          # so callers write fake.responses.create(...)

    async def create(self, *, model: str, **kwargs: Any) -> SimpleNamespace:
        self.calls[model] += 1
        fault = self.faults.pick(model)
        await asyncio.sleep(self.latency_s * (10 if isinstance(fault, openai.APITimeoutError) else 1))
        if fault:
            raise fault
        return SimpleNamespace(model=model, output_text=f"[{model}] answer to: {str(kwargs.get('input'))[:40]}")


class Citation(BaseModel):            # compact copies of Day 15's schemas
    doc_id: str
    quote: str


class Answer(BaseModel):
    text: str
    citations: list[Citation]
    degraded: bool = False            # tells the UI to show a "limited answer" banner


class DocChunk(BaseModel):
    id: str
    doc_id: str
    section: str
    applies_to: str
    text: str


STOP = {"the", "and", "how", "what", "does", "for", "with", "when", "which", "can", "you", "are", "orbit"}


def terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]+(?:[.-][a-z0-9_]+)*", text.lower()) if len(w) >= 3} - STOP


def load_chunks(data_dir: Path = DATA_DIR) -> list[DocChunk]:
    """One chunk per '## ' section of each Orbit doc (Day 25 chunks better; this is enough to cite)."""
    chunks = []
    for path in sorted((data_dir / "docs").glob("*.md")):
        _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
        meta = dict(line.split(": ", 1) for line in front.strip().splitlines() if ": " in line)
        for n, part in enumerate(body.split("\n## ")):
            title, _, text = part.strip().partition("\n")
            chunks.append(DocChunk(id=f"{meta['id']}#{n}", doc_id=meta["id"], section=title.strip("# \n"),
                                   applies_to=meta.get("applies_to", ""), text=text.strip()))
    return chunks


def keyword_search(question: str, chunks: list[DocChunk], k: int = 3) -> list[DocChunk]:
    """Term overlap needs no model call, so it still works when every provider is down."""
    q = terms(question)

    def score(c: DocChunk) -> int:               # a match in the doc id or heading counts double
        return 2 * len(q & terms(c.doc_id.replace("-", " ") + " " + c.section)) + len(q & terms(c.text))

    return sorted(chunks, key=score, reverse=True)[:k]

def degraded_answer(question: str, hits: list[DocChunk]) -> Answer:
    """Retrieval-only answer: no generation, only quotes and links the user can check."""
    hits = [h for h in hits if terms(question) & terms(h.section + " " + h.text)]
    if not hits:
        return Answer(text="Atlas can't reach its language models right now. Please try again in a few minutes.",
                      citations=[], degraded=True)
    def first_paragraph(text: str) -> str:      # skip tables, code and headings
        prose = (p for p in text.split("\n\n") if p.strip() and p.lstrip()[0] not in "|`#-*>")
        return next(prose, text).replace("\n", " ")[:160]

    cites = [Citation(doc_id=h.doc_id, quote=first_paragraph(h.text)) for h in hits]
    lines = [f"- {h.doc_id} > {h.section}: {c.quote}" for h, c in zip(hits, cites)]
    return Answer(text="Atlas can't generate an answer right now. The most relevant Orbit docs:\n" + "\n".join(lines),
                  citations=cites, degraded=True)


async def resilient_ask(llm: ResilientLLM, question: str, chunks: list[DocChunk]) -> tuple[Answer, CallMeta]:
    """Compact stand-in for Day 28's ask(): a model answer if possible, retrieval-only if not."""
    start = time.perf_counter()
    try:
        resp, meta = await llm.create(input=question, max_output_tokens=300)
        return Answer(text=resp.output_text, citations=[]), meta
    except AllModelsUnavailable as exc:
        ms = round((time.perf_counter() - start) * 1000, 1)
        meta = CallMeta("none", exc.attempts, fallback=True, degraded=True, latency_ms=ms)
        return degraded_answer(question, keyword_search(question, chunks)), meta


if __name__ == "__main__":                       # offline demos: no key, no services
    async def fallback_demo() -> None:
        fake = FakeAsyncClient(FaultInjector({"429": 0.3}, seed=3, down={MODEL}))
        llm = ResilientLLM(fake, [MODEL, *FALLBACK_MODELS], policy=RetryPolicy(base_s=0.01, cap_s=0.1),
                           failure_threshold=3)
        for q in ["How do leases work?", "What does ORB-1301 mean?", "How do I tune heartbeat_seconds?"]:
            _, meta = await llm.create(input=q, max_output_tokens=300)
            print(f"{meta.model:14} attempts={meta.attempts} fallback={meta.fallback} "
                  f"luna_breaker={llm.breakers[MODEL].state.value} upstream={dict(fake.calls)}")

    async def degraded_demo() -> None:
        fake = FakeAsyncClient(FaultInjector({}, down={MODEL, *FALLBACK_MODELS}))
        llm = ResilientLLM(fake, [MODEL, *FALLBACK_MODELS], policy=RetryPolicy(base_s=0.01, cap_s=0.1))
        answer, meta = await resilient_ask(llm, "How do leases and heartbeats work?", load_chunks())
        print(meta)
        print(answer.text)

    asyncio.run(fallback_demo())
    asyncio.run(degraded_demo())
