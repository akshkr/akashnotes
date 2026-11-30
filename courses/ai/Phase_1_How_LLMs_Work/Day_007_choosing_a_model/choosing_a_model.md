# Choosing a Model: Capability, Cost, Latency & Lifecycle

Orbit issue 63, a question in Hindi about Redis under Docker, is 280 tokens. Labelling 10,000 issues like it
costs about $0.59 on `gpt-6-luna` and $59 on `gpt-6-astra`, and teams often pay for the big one without
checking the cheap one. The ID you pick can also stop working: `gpt-5` and `o3` shut down on 2026-12-11.

## The big picture

```mermaid
flowchart TD
    C["Your 10 checked issues"] -->|"run on each tier"| T["Luna, Terra, Sol"]
    T -->|"measure"| S["Accuracy, latency, cost"]
    S -->|"cheapest that passes"| P["Model + effort"]
    P -->|"saved as"| E["ATLAS_MODEL in config"]
    E -->|"read at startup"| A["Atlas"]
    X["A shutdown date is announced"] -->|"re-run the checks"| C
```

You don't pick the best model; you pick the cheapest one that passes your own **checks**: a few real inputs
whose right answers you've confirmed by hand. A **tier** is one step on a provider's price ladder, from cheap
and fast to large and slow. The winner goes into config, not code, because every model has a **shutdown
date**, the day its ID stops answering.

> **Coming from Software Engineering?** It's instance sizing: start on the small box and move up only when a
> measurement says so. A model ID is a dependency with an end-of-life date, so it lives in config.

## How to decide

### 1. Two dials: tier and effort

| Model | Tier | $ in / out per 1M tokens | Effort values |
|---|---|---|---|
| `gpt-6-luna` | cheapest, the course default | $0.10 / $0.50 | `none` to `max` |
| `gpt-6.1-terra` | mid, fast | $1.00 / $5.00 | `none` to `max` |
| `gpt-6.1-sol` | strong | $2.00 / $10.00 | `low` to `max` |
| `gpt-6-astra` | flagship | $10.00 / $50.00 | `low` to `max` |
| Claude (Anthropic's own SDK) | `claude-haiku-5-5` to `claude-fable-5-2` | $0.10 / $0.50 to $8 / $40 (⚠ verify) | set with `output_config` |

Effort ([Day 6](../Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md)) is how long the model
thinks first, and those reasoning tokens bill as output. All four OpenAI models share a 1.05M-token context
window, so context rarely decides. Prices are as of 2026-11; verify on the
[pricing page](https://developers.openai.com/api/docs/pricing). Open-weight models such as `gpt-oss-120b`
trade the token bill for your own hardware;
[Day 91](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md) runs one.

### 2. Start cheap; step up only when checks fail

```mermaid
flowchart TD
    S["gpt-6-luna at effort low"] --> Q{"Passes your checks?"}
    Q -->|"yes"| SHIP["Ship it: save model and effort in config"]
    Q -->|"no"| E{"Effort already high?"}
    E -->|"no"| UP["Raise effort one step"]
    UP --> Q
    E -->|"yes"| T{"A bigger tier left?"}
    T -->|"yes"| NEXT["Next tier up, effort low"]
    NEXT --> Q
    T -->|"no"| FIX["Fix the prompt or the labels"]
```

Set the bar before you look at any result: for triage, at least 8 of 10 right. If a user waits on the answer,
add a latency bar too, because effort adds seconds. When nothing passes, the task or prompt is usually the
problem ([Day 9](../../Phase_2_Building_with_LLM_APIs/Day_009_effective_prompts/effective_prompts.md)), not
the model.

### 3. Price one issue on three tiers, by hand

Issue 63 plus the triage instructions is about 340 input tokens (counted as in
[Day 4](../Day_004_tokens/tokens.md)). Assume the reply, reasoning included, is 50 output tokens
(illustrative).

| Tier and effort | Input cost | Output cost | Per 10,000 issues |
|---|---|---|---|
| `gpt-6-luna`, low | 340 × $0.10 / 1M = $0.000034 | 50 × $0.50 / 1M = $0.000025 | $0.59 |
| `gpt-6.1-terra`, low | $0.00034 | $0.00025 | $5.90 |
| `gpt-6.1-sol`, low | $0.00068 | $0.00050 | $11.80 |
| `gpt-6-luna`, high (about 1,050 out) | $0.000034 | $0.000525 | $5.59 |

The flagship would be $59. Look at the last row: Luna thinking for 1,000 more tokens costs about as much as
Terra at low effort. The two dials overlap, so only a measurement says which is better.

### 4. Models retire: keep the ID in config

```mermaid
stateDiagram-v2
    state "Available" as A
    state "Deprecated: still works" as D
    state "Shut down: calls fail" as X
    [*] --> A: released
    A --> D: shutdown date announced
    D --> X: the shutdown date arrives
    note right of D
        gpt-5, o3: 2026-12-11
        gpt-4o, gpt-4.1: 2027-01-14
    end note
```

An **alias** is a bare ID the provider can move to a newer version (`gpt-5.5`); a **snapshot** is a frozen,
dated one (`gpt-5.5-2026-04-23`). GPT-6 models are alias-only for now, so there's nothing dated to pin.
OpenAI gives generally available models at least 6 months' notice
([deprecations page](https://developers.openai.com/api/docs/deprecations)). Atlas reads
the model ID from config (`ATLAS_MODEL`), never from code, so changing models never means editing code. You
re-run your checks before you switch
([Day 21](../../Phase_2_Building_with_LLM_APIs/Day_021_prompts_as_code/prompts_as_code.md) pins the model next
to each prompt version and drills the migration).

> **Watch out:** A retired ID fails only when it's called, often months after the deprecation notice. Check
> `client.models.retrieve(MODEL).shutdown_date` at startup: it's `None` until a shutdown is scheduled, then a
> date.

## Try it

```toy cost
{"title": "Input cost of one issue at the flagship's price", "pricePerMillion": 10,
 "min": 50, "max": 1000, "step": 50, "initial": 100}
```

This prices input only, at the flagship's $10 per 1M. Drag to 300 words, a long Orbit issue, and read the
Hindi row, the language of issue 63. Then divide by 100 for `gpt-6-luna`: 10,000 issues that long cost
about $1 of input, not $102.

## The code

```python
# script_id: day_007_choosing_a_model/compare_tiers
# run: needs key · uv add "openai>=3.46,<4"
import json
import os
import statistics
import time
from pathlib import Path

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")  # what Atlas runs today
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
PRICES = {  # USD per 1M tokens (input, output), as of 2026-11; verify
    "gpt-6-luna": (0.10, 0.50),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6.1-sol": (2.00, 10.00),
}
PASS_MARK = 8  # out of 10, set before you look at any result
RULES = (
    "You triage issues for Orbit, a Python background-jobs library. "
    "Reply with one component name and nothing else: core, scheduler, "
    "flows, broker-redis, broker-postgres, broker-sqs, cli, dashboard, "
    "retries, results, observability, auth, docs."
)

def read_jsonl(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]

issues = {i["id"]: i for i in read_jsonl(DATA_DIR / "issues/issues.jsonl")}
checks = read_jsonl(DATA_DIR / "eval/extraction_gold.jsonl")[:10]
client = OpenAI()
passing = []
for model, (price_in, price_out) in PRICES.items():  # cheapest first
    right = 0
    seconds = []
    cost = 0.0
    for check in checks:
        issue = issues[check["issue_id"]]
        start = time.perf_counter()
        r = client.responses.create(
            model=model, instructions=RULES, reasoning={"effort": "low"},
            input=f"{issue['title']}\n\n{issue['body']}",
        )
        seconds.append(time.perf_counter() - start)
        answer = r.output_text.strip().strip(".`'\" ").lower()
        if answer in check["components"]:  # two-label issues accept either
            right += 1
        cost += (r.usage.input_tokens * price_in
                 + r.usage.output_tokens * price_out) / 1_000_000
    if right >= PASS_MARK:
        passing.append(model)
    print(f"{model:<14} {right:>2}/10  p50 {statistics.median(seconds):.1f} s"
          f"  max {max(seconds):.1f} s  ${cost * 1000:.2f} per 10k issues")

pick = passing[0] if passing else None
print("cheapest that passes:", pick or "none, so fix the prompt first")
if pick and pick != MODEL:
    print(f"change config: ATLAS_MODEL={pick}")
```

```text
Output pending: filled from a recorded run.
```

Look for one row per tier with its score, median (p50) and slowest latency, and its cost scaled to 10,000
issues, then the cheapest model that cleared 8 of 10. If Terra beats Luna by one item, find that item before
paying ten times more: print `check["issue_id"]` on a wrong answer. Issues 10 and 83 are two-line reports
whose label is a judgment call.

Cost: about $0.02 for all 30 calls, mostly Sol (illustrative token counts; prices as of 2026-11; verify at the
[pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "On 10 hand-checked triage issues with a pass mark of 8, gpt-6-luna scores 9/10 and gpt-6.1-sol scores 10/10. Sol costs 20 times as much. Which do you ship?",
   "options": ["Sol, because it scored higher", "Luna, because it clears the bar and one item out of 10 is within noise", "Neither until both score 10/10"],
   "answer": 1, "why": "The rule is the cheapest model that passes your checks. One item on a 10-item set is too small a gap to pay 20 times more for."},
  {"q": "An app that calls gpt-5 starts failing on 2026-12-11 with no code change. What's the likely cause, and the fix?",
   "options": ["A rate limit; add retries", "The model reached its shutdown date; change the configured model ID and re-run your checks", "The API key expired; rotate it"],
   "answer": 1, "why": "gpt-5 shuts down on 2026-12-11. Retired models fail only when called, so keep the ID in config and check shutdown dates at startup."},
  {"q": "Every model tier, at every effort level, gets 5 of 10 triage issues right. What's most likely wrong?",
   "options": ["You need the flagship at maximum effort", "The prompt, or the hand-checked labels, not the model", "Ten items are too many to score"],
   "answer": 1, "why": "When even the strongest model at maximum effort does no better, the instructions are unclear or the expected answers are disputable. Fix those before buying a bigger model."}
]}
```

<details><summary>Go deeper: why 10 checks can't rank two close models</summary>

Each of 10 items is worth 10 points, so one lucky answer moves a score from 70% to 80%. The spread of a
measured accuracy p on n items is about √(p × (1 − p) / n), its standard error.

| Items (n) | Standard error at p = 0.8 | Rough 95% range |
|---|---|---|
| 10 | √(0.16 / 10) ≈ 0.13 | 80% ± 25 points |
| 100 | √(0.16 / 100) = 0.04 | 80% ± 8 points |
| 400 | √(0.16 / 400) = 0.02 | 80% ± 4 points |

So 10 checks can show a tier is clearly too weak (3/10), but they can't rank two models a few points apart.
That takes hundreds of items, and halving the error takes four times as many. A real eval set starts in
[Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md).

</details>

## Next

Each call here stands alone, but a chat needs the model to remember, and it forgets everything between calls:
[Day 8: Messages, Roles & Conversation State](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md).
