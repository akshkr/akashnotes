# Reliability: Backoff, Fallbacks & LLM Gateways

When gpt-6-luna starts returning 503s, one Atlas question can turn into 16 requests. Every user's
retries land at once, so a provider that was a little over capacity gets many times its traffic and stays
down longer. Atlas shouldn't go down with it.

## The big picture

```mermaid
flowchart TD
    Q["Atlas question"] --> B{"luna's breaker closed?"}
    B -->|"yes"| L["Call gpt-6-luna"]
    L -->|"ok"| A["Answer"]
    L -->|"429 or 5xx"| W["Back off: Retry-After, or a random wait"]
    W -->|"attempts left"| B
    W -->|"attempts used up"| F["Fallback: gpt-6.1-terra"]
    B -->|"no: open"| F
    F -->|"ok"| A
    F -->|"down too"| D["Degraded: doc quotes, no model"]
```

A **retry policy** decides which failures to try again and how long to wait between tries. A **circuit
breaker** stops calling a model that keeps failing, so a dead model costs nothing. A **fallback** answers with
another model, and a **degraded mode** answers with no model at all. Every path ends in an answer, not an error.

> **Coming from Software Engineering?** These are the Resilience4j or Polly patterns (resilience libraries for
> Java and .NET). What's new: a fallback model is a different program, with its own quality and price, so it
> needs its own eval.

## How it works

One question traces through the steps: "How do leases work?", asked every 10 seconds. Luna returns 503s from
t = 0 until t = 35 s, and the first one carries `retry-after: 2`.

### 1. Stacked retries make outages worse

```mermaid
flowchart TD
    Q["1 question"] -->|"your loop: 4 tries"| W["4 calls to the SDK"]
    W -->|"SDK: 4 attempts each"| R["16 requests"]
    R -->|"every user, in step"| P["A busy provider gets busier"]
```

[Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)'s client
sets `max_retries=3`. Wrap it in a loop of your own and the retries multiply. Keep **one** retry layer, and
retry only what waiting can fix: 429s, 5xx errors and network failures. A 400 or an out-of-credit 429 fails
the same way every time. (Re-asking for bad *content* is a separate tier, from
[Day 17](../../Phase_2_Building_with_LLM_APIs/Day_017_semantic_failures/semantic_failures.md).)

### 2. Back off with jitter, and respect Retry-After

| Attempt that failed | Ceiling: 0.5 s × 2^(attempt − 1), max 8 s | Wait |
|---|---|---|
| 1 | 0.5 s | random, 0–0.5 s |
| 2 | 1 s | random, 0–1 s |
| 3 | 2 s | random, 0–2 s |
| any, with `retry-after: 2` | the server's number | 2 s + random 0–0.5 s |

**Backoff** means waiting longer after each failure. **Jitter** is the random part: without it, 50 clients that
failed together all retry at exactly 0.5 s, then 1.5 s, in spikes. A `Retry-After` header is the server saying
how long to wait, so treat it as the minimum. Luna's first 503 said `retry-after: 2`, so Atlas tried again at
t = 2.1 s.

The SDK (openai 3.46) already reads `retry-after-ms`, then `retry-after` (seconds or a date), and honours waits
up to 2 minutes; past that it doesn't retry at all. Its own jitter only trims 0–25% off fixed waits. Once you
own the policy, build the client with `max_retries=0` and read `exc.response.headers` yourself; the SDK's
parser is private. Many 429s are self-inflicted: a client-side rate limiter (R5's `TokenBucket`) keeps Atlas
under its per-minute limits before the server has to say so.

### 3. A circuit breaker stops calling a dead model

```mermaid
stateDiagram-v2
    [*] --> closed
    closed --> open: 5 retryable failures in a row
    open --> half_open: 30 s have passed
    half_open --> closed: the one probe succeeds
    half_open --> open: the probe fails
```

The first question's 4 attempts all fail. The breaker counts failures in a row across questions, so the fifth,
at t = 10, opens it. The questions at t = 20 and 30 skip luna entirely. At t = 40 it goes **half-open** and
lets one test call, a **probe**, through; luna is back, so the breaker closes. Luna saw 6 calls in 40 seconds;
without the breaker it would have seen 17. Count only retryable failures: a breaker that trips on your own bad
request takes a healthy model out of service.

### 4. Fall back, then degrade

| Situation | Atlas answers with | Flag on the answer |
|---|---|---|
| luna works | luna's answer | none |
| luna's breaker is open, or its attempts ran out | gpt-6.1-terra's answer | `fallback=true` |
| both models are down | quotes from the top 3 doc sections by keyword search: two from the leases doc, one from the error codes | `degraded=true` |

Fall back to the same provider first: the same SDK and request shapes, so it's config, not new code. Terra costs 10 times as much per token ($1.00 vs $0.10 per 1M input tokens, as of 2026-11;
[verify](https://developers.openai.com/api/docs/pricing)), and it answers differently, so it must pass
[Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)'s eval gate. Keyword
search ([Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md)) needs no model call, so the degraded
answer still works when every provider is down. A fallback that has never fired is a guess:
[Day 90](../Day_090_capstone_r5_launch/capstone_r5_launch.md)'s chaos drill takes the primary down on purpose
and measures what users see.

## When to use it

| Option | Use it when | What to watch |
|---|---|---|
| SDK retries (`max_retries`, Day 12) | one service, short blips, no fallback model | It retries by status code, so it retries out-of-credit 429s too |
| Your own policy (`max_retries=0`, plus a breaker and fallbacks: R5's `ResilientLLM`) | user-facing calls, like Atlas's API from [Day 77](../Day_077_fastapi_serving/fastapi_serving.md), that need a fallback or a degraded answer | You own the tests, and every fallback path needs an eval |
| An **LLM gateway**: a proxy every service calls instead of the provider (LiteLLM's proxy server; its `Router` class does the same inside one app) | many services or teams sharing keys, spend caps, routing, fallbacks and logs | It sees every key and prompt. The course saw its fallbacks fire on `completion()`; check `responses()` on the version you pin (⚠ verify) |

> **Watch out:** LiteLLM 1.82.7 and 1.82.8 were [compromised on PyPI](https://github.com/BerriAI/litellm/issues/24518)
> (2026-03), so pin versions and verify hashes. A gateway holds every provider key, so a bad release leaks all of
> them; commit the lockfile (`uv.lock` records each package's hash).

## The code

The timeline from the steps, with a fake clock and seeded jitter, so it prints the same every run with no
real sleeps. Luna is a stand-in that raises the SDK's own `InternalServerError`.

```python
# script_id: day_084_reliability_fallbacks/retry_and_breaker
# run: runs · uv add openai
import random
import httpx2
import openai
rng = random.Random(1)  # seeded jitter: the same timeline every run
now = 0.0  # a fake clock in seconds, so nothing really sleeps

def luna(question):  # stand-in for responses.create: down until t = 35 s
    if now >= 35:
        return "gpt-6-luna"
    hint = {"retry-after": "2"} if now == 0 else {}  # the first 503 has one
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    response = httpx2.Response(503, headers=hint, request=request)
    raise openai.InternalServerError("503", response=response, body=None)

def backoff_s(attempt, exc, base_s=0.5, cap_s=8.0):
    retry_after = exc.response.headers.get("retry-after")
    if retry_after:  # the server knows its load: wait at least that long
        return float(retry_after) + rng.uniform(0, base_s)
    return rng.uniform(0, min(cap_s, base_s * 2 ** (attempt - 1)))

class CircuitBreaker:  # R5's, minus the timer that frees a lost probe
    failure_threshold = 5  # retryable failures in a row that open it
    reset_after_s = 30  # how long it stays open before one probe
    state = "closed"
    failures = 0
    def allow(self):
        if self.state == "open" and now - self.opened_at >= self.reset_after_s:
            self.state = "half_open"
            return True  # this call is the one probe
        return self.state == "closed"
    def record_success(self):
        self.failures = 0
        self.state = "closed"
    def record_failure(self):  # call it only for retryable failures
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = now

breaker = CircuitBreaker()
for t in [0, 10, 20, 30, 40]:  # one Atlas question every 10 seconds
    now = max(now, t)
    answer = "gpt-6.1-terra (fallback)"  # unless luna answers below
    for attempt in [1, 2, 3, 4]:  # R5 allows 4 attempts per model
        if not breaker.allow():
            break  # open: skip luna, and don't wait
        try:
            answer = luna("How do leases work?")  # a 400 would raise
            print(f"t={now:4.1f}s  {breaker.state}: luna ok")
            breaker.record_success()
            break
        except (openai.RateLimitError, openai.InternalServerError) as exc:
            print(f"t={now:4.1f}s  {breaker.state}: luna {exc.status_code}")
            breaker.record_failure()
            if breaker.state == "open" or attempt == 4:
                break  # don't sleep for nothing: fall back now
            now += backoff_s(attempt, exc)
    print(f"t={now:4.1f}s  {breaker.state}: answered by {answer}")
```

```text
t= 0.0s  closed: luna 503
t= 2.1s  closed: luna 503
t= 2.9s  closed: luna 503
t= 4.4s  closed: luna 503
t= 4.4s  closed: answered by gpt-6.1-terra (fallback)
t=10.0s  closed: luna 503
t=10.0s  open: answered by gpt-6.1-terra (fallback)
t=20.0s  open: answered by gpt-6.1-terra (fallback)
t=30.0s  open: answered by gpt-6.1-terra (fallback)
t=40.0s  half_open: luna ok
t=40.0s  closed: answered by gpt-6-luna
```

Read the luna lines: four calls in the first question, one at t = 10, none at t = 20 or 30, and the probe at
t = 40. Every question got an answer, and only the first user waited on backoff, for 4.4 s. R5's
`CircuitBreaker` adds a timer, so a probe lost to a crash can't block the breaker forever.

## Quick check

```toy quiz
{"questions": [
  {"q": "During a 10-minute provider outage, your logs show each user question sent 16 failing requests. What's the likely cause?",
   "options": ["The provider counts each request four times", "Your own retry loop wraps an SDK client that also retries", "The circuit breaker is set to half-open"],
   "answer": 1, "why": "Retries multiply across layers: 4 tries of your own × 4 SDK attempts = 16. Keep one retry layer and set the other's max_retries to 0."},
  {"q": "A model's circuit breaker has been open for its full cool-down and moves to half-open. What should happen next?",
   "options": ["All waiting requests go through at once", "One probe request goes through: success closes the breaker, failure opens it again", "The breaker resets its counter and stays open"],
   "answer": 1, "why": "One probe tests the model without flooding it. If every waiting request probed at once, a recovering model would get the spike the breaker exists to prevent."},
  {"q": "A chat request gets a 429 with retry-after: 60, and a user is waiting for the answer. What's the best move?",
   "options": ["Sleep 60 seconds, then retry", "Retry at once, with jitter", "Answer from the fallback model now"],
   "answer": 2, "why": "Retry-After is a minimum, so retrying sooner is wasted, and a minute is longer than a user will wait. Falling back gives an answer now; batch jobs can afford to sleep."}
]}
```

## Next

Atlas now survives a provider outage, but it still pays full price every time a user asks a question it has
answered before; that's [Day 85: Caching & Cost Optimization at Scale](../Day_085_caching_cost_scale/caching_cost_scale.md).
