# Cost & Latency Engineering: Caching, Batch & Budgets

Atlas starts every question with the same Orbit configuration reference, about 1,700 tokens, and pays full
price for the model to read it again each time. The nightly extraction of all 240 Orbit issues runs at full
price too, though nobody reads the results before morning. And one bug in a loop can multiply the bill
before anyone looks.

## The big picture

```mermaid
flowchart TD
    B["Atlas's bill"] --> R["Repeated: the same prefix on every call"]
    B --> U["Needlessly urgent: jobs nobody waits for"]
    B --> X["Runaway: a bug or a loop"]
    R -->|"prompt caching"| R2["Repeats bill at 0.1× input"]
    U -->|"Batch or Flex"| U2["50% off"]
    X -->|"a budget"| X2["The run stops"]
```

Much of a bill is waste of these three kinds. **Prompt caching** lets the API reuse its work on a prompt's
start (its **prefix**) when the next call starts with exactly the same tokens. The **Batch API** takes work
that can wait and returns it within 24 hours at half price; Flex gives the same discount on slower single
calls. A **budget** is a spending limit your code checks before each call.

> **Coming from Software Engineering?** Prompt caching works like Docker's layer cache: change one line near
> the top of a Dockerfile and every later layer rebuilds, so put the steps that rarely change first.

## How it works

### 1. Work the saving by hand

Atlas answers 1,000 questions in half an hour on gpt-6-luna. Each is the 1,700-token prefix (rules plus the
configuration reference) and a 50-token question. Input only, per 1M tokens: $0.10 plain, $0.125 to write
the cache, $0.01 to read it.

| Layout | Call 1 | Each later call | 1,000 calls |
|---|---|---|---|
| No caching | 1,750 plain = $0.000175 | 1,750 plain = $0.000175 | $0.175 |
| Cached prefix | 1,700 written + 50 plain = $0.000218 | 1,700 read + 50 plain = $0.000022 | $0.022 |

Call 1 costs about 25% more, because writing the cache costs extra. Every later call costs about an eighth, so the
1,000 calls cost 87% less. Prices as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing).

### 2. Put what never changes first

```json
[
  {"role": "developer", "content": [
    {"type": "input_text",
     "text": "You are Atlas. Answer from this reference: <about 1,700 tokens>",
     "prompt_cache_breakpoint": {"mode": "explicit"}}]},
  {"role": "user", "content": "What is the default lease_seconds?"}
]
```

The match runs from the first token, so the fixed text goes first and the question last. A prefix needs at
least 1,024 tokens to be cached. By default the API writes everything up to your last message, question
included; a `prompt_cache_breakpoint` plus `prompt_cache_options={"mode": "explicit"}` writes only the part
that repeats.

> **Watch out:** A timestamp or a user's name at the top makes every prefix unique: no call ever hits, and
> each one pays the 1.25× write. Changing the tools or reasoning effort between calls breaks the match too.

### 3. Writes last for a TTL

```mermaid
sequenceDiagram
    participant A as Atlas
    participant API as OpenAI API
    participant C as Prompt cache
    A->>API: call 1: prefix + question 1
    API->>C: miss: write the prefix at 1.25× input
    A->>API: call 2, 4 min later: prefix + question 2
    API->>C: hit: read the prefix at 0.1× input
    Note over C: the entry lasts at least 30 min (the TTL)
    A->>API: call 3, 2 hours later
    API->>C: expect a miss: write again at 1.25×
```

The **TTL** (time to live) is how long a cache entry is kept: `"30m"` by default, or `"12h"` at a 2.5× write.
Calls an hour apart can miss every time on 30 minutes and pay more than no caching; a 12-hour TTL wins from
the third call inside 12 hours.

### 4. Batch or Flex what can wait

```mermaid
flowchart TD
    J["An Atlas job"] --> W{"Is a user waiting?"}
    W -->|yes| S["Standard call"]
    W -->|"no: results by tomorrow are fine"| B["Batch API: one JSONL file, results within 24 h"]
    W -->|"no, but the code waits for each reply"| F["Flex: service_tier='flex', slower replies"]
    B --> H["50% of the Standard price"]
    F --> H
```

The nightly extraction fits Batch: one line of JSONL (JSON Lines, one object per line) per issue, up to
50,000 lines. Flex is in beta: when capacity is short it returns an unbilled `429 Resource Unavailable`, so
retry it or fall back to `service_tier="auto"`.

### 5. A budget stops the run

Say the nightly job runs on Flex, one call at a time, and a bug makes each call cost $0.0017, four times the
usual. The job has a $0.15 budget. Before each call, a small `Budget` class adds a guess for the next call
(the average so far) to the run's total (illustrative numbers):

| After call | Run total | Total + next call | Check |
|---|---|---|---|
| 1 | $0.0017 | $0.0034 | go |
| 87 | $0.1479 | $0.1496 | go |
| 88 | $0.1496 | $0.1513 | **stop: raise `BudgetExceeded`** |

The job spends $0.15, not $0.41, and the 88 finished records are saved, so a rerun skips them. The check runs
between calls, so no paid call is lost halfway.

One more lever changes the work itself: a lower reasoning effort or a cheaper model tier, measured per task
([Day 7](../../Phase_1_How_LLMs_Work/Day_007_choosing_a_model/choosing_a_model.md)'s method). For latency,
report p95 (the time 95% of calls beat; [primer A10](../../Appendix_Primers/A10_backend_production_vocabulary.md))
rather than the average; [Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)
measures it with traces.

## Try it

```toy cost
{"title": "Is this prefix long enough to cache?", "pricePerMillion": 10, "cachedPerMillion": 1,
 "cacheMinTokens": 1024,
 "languages": [{"name": "English", "perWord": 1.33}, {"name": "Python", "perWord": 1.9}],
 "min": 100, "max": 2000, "step": 50, "initial": 400}
```

This prices one call's prefix at the flagship gpt-6-astra's rates, $10 per 1M and $1 per 1M cached, so the
cents show. Both rows start too short to cache, so every call pays the full price. Drag right: Python can
cache from 550 words, because code splits into more tokens per word, and English from 800. Past the line, a
cache hit costs a tenth: at 800 words, $0.0011 instead of $0.0106.

## The code

```python
# script_id: day_018_cost_latency_caching/cache_hit
# run: needs key · uv add "openai>=3.46,<4"
import os
from pathlib import Path
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
# USD per 1M tokens, as of 2026-11 (verify on the pricing page)
PRICES_PER_1M = {"gpt-6-luna": {"input": 0.10, "write_30m": 0.125,
                                "cached": 0.01, "output": 0.50}}
client = OpenAI()
reference = DATA_DIR / "docs" / "configuration-reference.md"
PREFIX = ("You are Atlas. Answer in one sentence from this reference.\n\n"
          + reference.read_text(encoding="utf-8"))  # same bytes every call

def cost_from_usage(usage, model: str) -> float:  # Day 12's, plus writes
    price = PRICES_PER_1M[model]
    d = usage.input_tokens_details
    plain = usage.input_tokens - d.cached_tokens - d.cache_write_tokens
    dollars = (plain * price["input"] + d.cached_tokens * price["cached"]
               + d.cache_write_tokens * price["write_30m"]
               + usage.output_tokens * price["output"])
    return dollars / 1_000_000

def ask(question: str):
    fixed = {"type": "input_text", "text": PREFIX,
             "prompt_cache_breakpoint": {"mode": "explicit"}}  # cache to here
    return client.responses.create(
        model=MODEL, reasoning={"effort": "none"},  # keep effort fixed
        prompt_cache_options={"mode": "explicit", "ttl": "30m"},
        input=[{"role": "developer", "content": [fixed]},
               {"role": "user", "content": question}])  # changes every call

questions = ["What is the default lease_seconds?",
             "Which section sets the OTLP endpoint?"]
for n, question in enumerate(questions, start=1):
    u = ask(question).usage
    d = u.input_tokens_details
    price = PRICES_PER_1M[MODEL]
    uncached = (u.input_tokens * price["input"]
                + u.output_tokens * price["output"]) / 1_000_000
    print(f"call {n}: input {u.input_tokens:,} · written "
          f"{d.cache_write_tokens:,} · cached {d.cached_tokens:,}")
    print(f"  ${cost_from_usage(u, MODEL):.6f} vs ${uncached:.6f} uncached")
```

```text
Output pending: filled from a recorded run.
```

What to look for: call 1 writes the prefix and costs a little more than uncached. Call 2 reports the same
tokens as `cached` and costs a fraction of its uncached price. Run it twice within 30 minutes and call 1
hits too.

Cost: under $0.001 on gpt-6-luna for both calls (prices as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "After a deploy, an app's cached input tokens drop to 0, though its long instructions didn't change. What's the likely cause?",
   "options": ["A timestamp or request id now sits at the top of the prompt", "The provider cut the cached price", "The answers got longer"],
   "answer": 0, "why": "Caching matches from the first token, so anything that changes per request must go after the fixed part."},
  {"q": "A job extracts 240 issues every night, and nobody reads the results until morning. What cuts its cost most simply?",
   "options": ["Streaming each reply", "The Batch API: half price, results within 24 hours", "A bigger model, so each call ends sooner"],
   "answer": 1, "why": "No one is waiting, so trading speed for a 50% discount costs nothing."},
  {"q": "A prompt with a 1,500-token fixed start runs once a day. What does default prompt caching do to its cost?",
   "options": ["Cuts its input cost to a tenth", "Raises it a little: each call misses and pays the 1.25× write", "Nothing, because the prefix is too short"],
   "answer": 1, "why": "A write is paid back only by later reads inside the TTL; one call a day never reads."}
]}
```

<details><summary>Go deeper: why a cached prefix is cheaper</summary>

Before writing anything, the model turns every input token into internal key and value states, the attention
bookkeeping from [Day 5](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md).
For a fixed prefix those states are always the same, so the provider stores them and skips the work next
time. The cache holds those states, not your text. That's also why the match must be exact from the first
token: each token's state depends on every token before it, so one changed token near the top changes
everything after it.

</details>

## Next

The prompt is now cheap to send, but nothing yet stops an edit from quietly breaking it;
[Day 19: Testing LLM Code](../Day_019_testing_llm_code/testing_llm_code.md) tests the code around the model
for free, offline.
