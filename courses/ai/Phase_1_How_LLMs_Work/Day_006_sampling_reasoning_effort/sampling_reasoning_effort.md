# Controlling Generation: Sampling & Reasoning Effort

An Orbit job with `retries=5` fails every time. Between attempts it waits at most 30 seconds in total
(2 + 4 + 8 + 16), but a model that slips and counts five retries says 62. The old tutorial
fix, `temperature=0`, gets an HTTP 400 on today's models, and wouldn't fix this slip anyway.

## The big picture

```mermaid
flowchart TD
    P["Prompt: the retry question"] --> E{"Reasoning effort"}
    E -->|"low to max: think first"| R["Hidden reasoning tokens, billed as output"]
    R --> S["Scores for every possible next token"]
    E -->|"none: answer at once"| S
    S -->|"sampling: temperature, top-p (effort none only)"| K["Pick one token"]
    K -->|"append it, then repeat"| S
```

Two knobs shape an answer. **Reasoning effort** sets how much the model thinks first, writing **reasoning
tokens**: hidden working-out you never see but pay for. **Sampling** is how each visible token is picked from
the scores, and you can tune it only at effort `none`, on some models.

## How it works

### 1. A distribution by hand

Atlas has written "It waits at most" and must pick the next token. Suppose the model scores five candidates
(toy numbers). **Softmax** turns scores into probabilities: raise e (about 2.718) to each score, then divide by
the total, so they add up to 1.

| Next token | Score | Probability | Where it comes from |
|---|---|---|---|
| `30` | 2 | 0.636 | 2 + 4 + 8 + 16: four retries, right |
| `62` | 1 | 0.234 | counts five retries |
| `32` | 0 | 0.086 | the fifth delay alone |
| `16` | −1 | 0.032 | the last delay alone |
| `10` | −2 | 0.012 | the fixed backoff's delay |

Each extra point of score makes a token about 2.7 times as likely. Picked at random this way, more than 1 answer in 3 is wrong.

### 2. Temperature and top-p reshape it

**Temperature** divides every score by T before softmax: below 1 it widens the gaps, above 1 it narrows them.
**Top-p** keeps the fewest top tokens whose probabilities add up to at least p, then rescales them to sum to 1.

| Next token | T = 0.5 | T = 1 | T = 2 | top-p 0.9 (at T = 1) |
|---|---|---|---|---|
| `30` | 0.865 | 0.636 | 0.429 | 0.665 |
| `62` | 0.117 | 0.234 | 0.260 | 0.245 |
| `32` | 0.016 | 0.086 | 0.158 | 0.090 |
| `16` | 0.002 | 0.032 | 0.096 | cut |
| `10` | 0.000 | 0.012 | 0.058 | cut |

Neither knob changes the order. Low temperature helps here only because `30` already leads; if the model
favoured `62`, it would lock in the wrong answer.

### 3. Reasoning changes the scores

At effort above `none`, the model first works the problem in reasoning tokens ("retries=5 is five attempts,
so four retries..."), and that working-out pushes `30` far ahead. You pay in tokens and time
(illustrative numbers):

| Effort | Reasoning tokens | Latency | Answer |
|---|---|---|---|
| `none` | 0 | about 0.5 s | `30`, sometimes `62` |
| `low` | about 150 | about 1.5 s | `30` |
| `medium` (the default) | about 600 | about 4 s | `30` |

The levels run `none`, `low`, `medium`, `high`, `xhigh` and `max`. Reasoning tokens bill at the output price,
so pick the lowest effort that passes your checks.

### 4. Sampling works only at effort `none`

| Model | Effort values | `temperature`, `top_p` |
|---|---|---|
| `gpt-6-luna` (course default) | `none` to `max` | at effort `none` only |
| `gpt-6.1-terra` | `none` to `max` | at effort `none` only |
| `gpt-6.1-sol` | `low` to `max` | never |
| `gpt-6-astra` | `low` to `max` (`none` returns 400) | never |

> **Watch out:** A call with `temperature` and no `reasoning` setting runs at the default effort, `medium`,
> so the API rejects it with HTTP 400. Set `reasoning={"effort": "none"}` too, or drop `temperature`.

Even at temperature 0, don't make tests expect one exact reply; check its properties and mock the client
([Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md)).

### 5. The cap covers the thinking too

```mermaid
stateDiagram-v2
    state "Model writes reasoning, then the answer" as Writing
    state "completed: output_text holds the answer" as Done
    state "incomplete: reason max_output_tokens" as Cut
    [*] --> Writing
    Writing --> Done: finished within max_output_tokens
    Writing --> Cut: hit the cap, maybe mid-thought
```

`max_output_tokens` counts reasoning and visible tokens together. A high-effort call with a small cap can
spend it all thinking, so `output_text` comes back empty or partial, and you're still billed. Start with
about 25,000 and always check `status` before you read the text.

## Try it

```toy softmax
{"title": "Reshape the next-token scores",
 "labels": ["30", "62", "32", "16", "10"],
 "logits": [2, 1, 0, -1, -2],
 "scoreLabel": "score", "topLabel": "most likely next token"}
```

The widget has no temperature slider, so apply it by hand. Temperature 2 halves every score: set them to 1,
0.5, 0, −0.5 and −1, and watch the wrong numbers gain. Temperature 0.5 doubles the original scores: 4, 2, 0,
−2, −4. Now make the model favour the slip at that temperature: set `30` to 2 and `62` to 4. `62` wins 0.865
of the time, up from 0.636 at temperature 1. Low temperature makes the wrong answer more certain, not less.

## The code

```python
# script_id: day_006_sampling_reasoning_effort/effort_sweep
# run: needs key · uv add openai
import os
import time

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
INPUT_PRICE = 0.10  # gpt-6-luna, USD per 1M tokens (as of 2026-11; verify)
OUTPUT_PRICE = 0.50  # reasoning tokens bill at this price too

# stand-in: two facts from Orbit's retries doc, typed in; D28 retrieves docs
DOC = (
    "`retries` is the job's maximum number of attempts, counting the "
    "first.\nExponential backoff waits 2^n seconds before retry n "
    "(1 for the first retry)."
)
QUESTION = (
    "A job has retries=5 and exponential backoff, and every attempt fails. "
    "At most how many seconds does it wait in total between attempts? "
    "Reply with only the number."
)

client = OpenAI()
for effort in ["none", "low", "medium"]:
    start = time.perf_counter()
    resp = client.responses.create(
        model=MODEL,
        instructions=f"Answer from this Orbit doc:\n{DOC}",
        input=QUESTION,
        reasoning={"effort": effort},
        max_output_tokens=25_000,  # room for reasoning plus the answer
    )
    seconds = time.perf_counter() - start
    if resp.status != "completed":  # e.g. the cap cut it off
        print(f"{effort:<7} {resp.status}: {resp.incomplete_details}")
        continue
    usage = resp.usage
    thinking = usage.output_tokens_details.reasoning_tokens
    cost = (usage.input_tokens * INPUT_PRICE
            + usage.output_tokens * OUTPUT_PRICE) / 1_000_000
    answer = resp.output_text.strip()
    print(f"{effort:<7} answer={answer:<4} right={answer == '30'}  "
          f"reasoning={thinking:>4}  output={usage.output_tokens:>4}  "
          f"{seconds:.1f}s  ${cost:.6f}")
```

```text
Output pending: filled from a recorded run.
```

Read the `right` column first: it's the only one that says which effort is worth paying for. Then watch
`reasoning`, latency and cost climb together from `none` to `medium`.

Cost: under $0.01 on gpt-6-luna for all three calls (prices as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "You add temperature=0 to a gpt-6-luna call that has no reasoning setting, and the API returns HTTP 400. Why?",
   "options": ["Temperature must be above 0", "The default effort is medium, and sampling settings work only at effort none", "gpt-6-luna doesn't accept temperature at any setting"],
   "answer": 1, "why": "With no reasoning setting the call runs at medium effort. Set reasoning={\"effort\": \"none\"} as well, or drop temperature."},
  {"q": "At effort none, the answer a model scores highest for a multi-step arithmetic question is wrong. Which change most likely fixes it?",
   "options": ["Lower the temperature", "Set top_p to 0.5", "Raise the reasoning effort so it works the problem first"],
   "answer": 2, "why": "Temperature and top-p reshape the model's scores but never change their order, so both make its wrong top answer more likely. Reasoning works the problem first, which changes the scores themselves."},
  {"q": "A high-effort call returns status \"incomplete\" and an empty output_text. What's the likely cause?",
   "options": ["Reasoning used up max_output_tokens before the answer began", "The model refused the question", "The temperature was too low"],
   "answer": 0, "why": "The cap counts reasoning and visible tokens together, and you're billed for what was spent. Raise the cap (start near 25,000) or lower the effort."}
]}
```

## Next

You know how hard to make one model think, but not which model to pay for; that's
[Day 7: Choosing a Model: Capability, Cost, Latency & Lifecycle](../Day_007_choosing_a_model/choosing_a_model.md).
