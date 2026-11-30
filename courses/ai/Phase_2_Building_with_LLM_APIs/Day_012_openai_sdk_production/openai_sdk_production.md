# The OpenAI SDK in Production Code

On a flaky network, one Atlas question can hang for half an hour before it fails. [Day 8](../Day_008_messages_and_state/messages_and_state.md)'s chat uses the SDK's defaults: up to 600 seconds per attempt, and three attempts. Nobody can say what last week's questions cost, either.

## The big picture

```mermaid
flowchart TD
    A["Atlas code: chat, triage, search"] -->|"every model call"| C["complete()"]
    C -->|"30 s timeout, 3 retries"| S["OpenAI SDK and API"]
    S -->|"Response"| U["usage turned into dollars"]
    U --> L["one JSON line in calls.jsonl"]
    L -->|"returns the Response"| A
    S -->|"error, after the retries"| E["log the error, re-raise it"]
```

All model calls go through one small **wrapper** function, `complete()`. It sets a **timeout** (how long one attempt may take) and a **retry budget** (`max_retries`: how many times the SDK re-sends a failed request). It also prices each call and writes one log line. Because every call goes through `complete()`, it's also the one place to swap providers.

> **Coming from Software Engineering?** It's the thin adapter you'd put around any vendor client, like Stripe's: callers depend on your function, never on the vendor's SDK.

## How it works

### 1. Read one failure by hand

Atlas asks "Does Orbit run each job exactly once?" and gets back `openai.RateLimitError`, status 429. A **transient** error may pass if you send the request again; a **permanent** one fails the same way every time. The status alone doesn't tell you which: the error's message and `code` do (the [error codes guide](https://developers.openai.com/api/docs/guides/error-codes) lists them).

| You catch | Status | Transient? | What to do |
|---|---|---|---|
| `RateLimitError`: a rate limit | 429 | yes | wait, then retry |
| `RateLimitError`: out of credit | 429 | no | add credit ([Day 2](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md)'s billing error) |
| `InternalServerError` | 500 and up | yes | retry later |
| `APIConnectionError`, `APITimeoutError` | none: no answer came | yes | retry; check the network |
| `BadRequestError`, `AuthenticationError`, `NotFoundError` | 400, 401, 404 | no | fix the request, key or model ID |

Every class here inherits from `openai.APIError`, so one `except openai.APIError` catches them all.

### 2. Let the SDK retry, with a timeout you chose

The SDK already retries connection errors, 408, 409, 429 and every 5xx, waiting longer each time (0.5 s, then 1 s, up to 8 s). Its defaults are 2 retries and 600 s per attempt, so `complete()` builds the client as `OpenAI(timeout=30.0, max_retries=3)`. The same question on a busy minute:

```mermaid
sequenceDiagram
    participant C as complete()
    participant S as OpenAI SDK
    participant O as OpenAI API
    C->>S: responses.create(...)
    S->>O: attempt 1
    O-->>S: 429, rate limit
    Note over S: waits about 0.5 s
    S->>O: attempt 2 (retry 1 of 3)
    O-->>S: 200, Response with usage
    S-->>C: one Response
```

Your code sees one call and one answer. The timeout is per attempt, so the worst case is 4 × 30 s plus about 3.5 s of waits: two minutes, unless the server asks for longer waits. The SDK picks retries by status, not by `code`, so it retries out-of-credit 429s too. For one slow call, `client.with_options(timeout=120.0)` returns a copy with its own settings.

> **Watch out:** Don't wrap `complete()` in your own retry loop for these errors. Four tries of your own around 1 + 3 SDK attempts can send 16 requests and keep a user waiting for minutes.

### 3. Turn usage into dollars

Every response carries `usage`. [Day 2](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md) priced one call by hand; `cost_from_usage()` does it on every call. **Cached** input tokens (a prompt start that OpenAI saw recently) bill at a tenth of the input price on gpt-6-luna. Atlas's question with the whole FAQ in its instructions (illustrative counts):

| Part of `usage` | Tokens | Price per 1M | Dollars |
|---|---|---|---|
| input, not cached | 50 | $0.10 | 0.000005 |
| input, cached (`input_tokens_details.cached_tokens`) | 1,400 | $0.01 | 0.000014 |
| output, reasoning included | 200 | $0.50 | 0.000100 |
| **the call** | | | **0.000119** |

Reasoning tokens are already inside `output_tokens`, so adding them again double-counts. At 10,000 such calls a day, that's $1.19 a day. [Day 18](../Day_018_cost_latency_caching/cost_latency_caching.md) adds cache writes, which bill a little above the input price.

### 4. Write one log line per call

`complete()` appends one JSON object per line (**JSONL**) to `logs/calls.jsonl`, for answers and failures alike (wrapped here to fit):

```text
{"label": "faq", "model": "gpt-6-luna", "request_id": "req_…",
 "status": "completed", "in": 1450, "out": 200, "cached": 1400,
 "latency_s": 0.82, "cost_usd": 0.000119, "ts": "2026-11-30T10:42:13Z"}
{"label": "faq", "model": "gpt-6-luna", "error": "APITimeoutError",
 "request_id": null, "ts": "2026-11-30T10:43:01Z"}
```

Log ids and counts, never prompts or answers: those can hold user data. The `request_id` names the exact request when you write to OpenAI support; a call that got no answer has none. Add up `cost_usd` and you have the bill. [Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md) goes from single calls to traces of whole runs.

## When to use it

**Responses or Chat Completions?** Chat Completions is OpenAI's older API; you'll meet it in legacy code, tutorials and other servers.

| You're working on | Use | Why |
|---|---|---|
| New code | Responses | This course's API; tool calling on gpt-6-astra, gpt-6.1-sol and gpt-6.1-terra requires it |
| Legacy code on Chat Completions | Chat Completions, until you change that code | Still supported; the [migration guide](https://developers.openai.com/api/docs/guides/migrate-to-responses) maps each field |
| An OpenAI-compatible server | The endpoint it serves | Ollama and vLLM serve both; [Day 91](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md) covers local models |

The same call in both shapes:

```python
# script_id: day_012_openai_sdk_production/both_shapes
# fragment: Responses first, then Chat Completions (legacy)
r = client.responses.create(model=MODEL, instructions=RULES, input=question)
print(r.output_text, r.usage.input_tokens, r.usage.output_tokens)

cc = client.chat.completions.create(model=MODEL, messages=[
    {"role": "developer", "content": RULES},
    {"role": "user", "content": question}])
print(cc.choices[0].message.content,
      cc.usage.prompt_tokens, cc.usage.completion_tokens)
```

## The code

```python
# script_id: day_012_openai_sdk_production/complete
# run: needs key · uv add "openai>=3.46,<4"
import json, os, time
from pathlib import Path
import openai
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
LOG = Path(os.environ.get("ATLAS_LOG_DIR", "logs")) / "calls.jsonl"
# USD per 1M tokens, as of 2026-11 (verify on the pricing page)
PRICES_PER_1M = {"gpt-6-luna": {"input": 0.10, "cached": 0.01, "output": 0.50}}
client = OpenAI(timeout=30.0, max_retries=3)  # defaults: 600 s and 2 retries

def cost_from_usage(usage, model: str) -> float:
    price = PRICES_PER_1M[model]  # a KeyError beats a silent $0
    cached = usage.input_tokens_details.cached_tokens
    fresh = usage.input_tokens - cached
    dollars = (fresh * price["input"] + cached * price["cached"]
               + usage.output_tokens * price["output"])  # reasoning is inside
    return dollars / 1_000_000

def log_call(row: dict) -> None:  # one JSON line per call: ids, never prompts
    row["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")

def complete(input, *, label: str, model: str = MODEL, **kwargs):
    row = {"label": label, "model": model}
    start = time.perf_counter()
    try:
        r = client.responses.create(model=model, input=input, **kwargs)
    except openai.APIError as e:  # raised once the SDK's retries are used up
        row["error"] = type(e).__name__
        row["request_id"] = getattr(e, "request_id", None)  # None: no answer
        log_call(row)
        raise
    u = r.usage
    row.update({"request_id": r._request_id, "status": r.status,
                "in": u.input_tokens, "out": u.output_tokens,
                "cached": u.input_tokens_details.cached_tokens,
                "latency_s": round(time.perf_counter() - start, 2),
                "cost_usd": round(cost_from_usage(u, model), 8)})
    log_call(row)
    return r

rules = ("You are Atlas. Answer in one sentence from this FAQ:\n"
         + (DATA_DIR / "docs" / "faq.md").read_text(encoding="utf-8"))
for q in ["Does Orbit run each job exactly once?",
          "What's the largest payload I can enqueue?"]:
    print("-", complete(q, label="faq", instructions=rules).output_text)

rows = [json.loads(line) for line in LOG.read_text().splitlines()]
total = sum(row.get("cost_usd", 0) for row in rows)
print(f"{len(rows)} calls logged, ${total:.6f} in all. Last line:")
print(rows[-1])
```

```text
Output pending: filled from a recorded run.
```

Look for two one-sentence answers, the running total, and the last log line. The FAQ is about 1,400 tokens, over the 1,024 that caching needs, so the second call's `cached` count can be above 0. `AsyncOpenAI` takes the same `timeout` and `max_retries` and raises the same errors; you `await` each call ([primer A4a](../../Appendix_Primers/A04a_async_python_basics.md)).

Cost: under $0.01 on gpt-6-luna for both calls (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An LLM chat app on a flaky network freezes for many minutes before it shows any error. What is the most likely cause?",
   "options": ["The model is thinking at a high reasoning effort", "The client keeps the OpenAI SDK's default timeout of 600 s per attempt", "The SDK doesn't retry network errors"],
   "answer": 1, "why": "The default timeout is 600 s for each attempt. Set one you can live with, such as 30 s for a chat."},
  {"q": "After the SDK's retries, a call still fails with a 429 whose message says the account is out of credit. What should you do?",
   "options": ["Retry with longer waits", "Add credit to the account", "Make a new API key"],
   "answer": 1, "why": "It has the same status as a rate limit, but no wait refills an empty balance. A person has to fix it."},
  {"q": "A response reports 300 output tokens, 200 of them reasoning tokens. How many output tokens do you pay for?",
   "options": ["300", "500", "100"],
   "answer": 0, "why": "Reasoning tokens are already counted inside output_tokens. Adding them again double-counts the bill."}
]}
```

<details><summary>Go deeper: the async client</summary>

While one async call waits on the network, others can run, so three calls take about as long as the slowest one:

```python
# script_id: day_012_openai_sdk_production/ask_all
# fragment: three questions at once
ac = AsyncOpenAI(timeout=30.0, max_retries=3)  # one client, shared

async def ask_all(questions: list[str]) -> list[str]:
    calls = [ac.responses.create(model=MODEL, input=q) for q in questions]
    responses = await asyncio.gather(*calls)
    return [r.output_text for r in responses]
```

Three things change when you build on it:

- **One client per process.** It holds the connection pool, so share it between tasks instead of making one per call.
- **Failures.** By default `gather` hands you the first exception and you lose the other results. Pass `return_exceptions=True` to get errors back as values next to the answers.
- **The same receipt.** An async `complete()` must price and log each call exactly like the sync one, so both write the same `calls.jsonl`.

Async is optional today and needed from [Day 22](../Day_022_capstone_r1_extractor/capstone_r1_extractor.md), where Atlas extracts many issues at once. [Primer A4a](../../Appendix_Primers/A04a_async_python_basics.md) covers `await` and `gather`.

</details>

## Next

Every call now leaves a receipt, but the user still waits for the whole answer before seeing a word; [Day 13: Streaming Responses](../Day_013_streaming/streaming.md) shows the answer as the model writes it.
