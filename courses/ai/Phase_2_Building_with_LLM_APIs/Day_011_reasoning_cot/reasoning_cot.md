# Reasoning: Chain-of-Thought & Reasoning Models

A job has `lease_seconds=300` and heartbeats every 30 seconds; at t=115 its worker freezes for 290 seconds.
Can it run twice? The freeze is shorter than the lease, so a one-line answer says "no", but it's "yes": the
error ORB-1101 `LeaseExpired`, which 13 of Orbit's 240 issues mention.

## The big picture

```mermaid
flowchart TD
    Q["Multi-step question"] --> C["CoT prompt at effort none"]
    Q --> E["Plain prompt at effort low or higher"]
    C -->|"visible steps"| A["Reply ending 'Final answer: yes'"]
    E -->|"hidden reasoning tokens"| A
    A -->|"code reads the last line"| F["yes"]
```

A model writes one token at a time, and each token can read every token before it. So steps written first
give the answer something to build on. **Chain-of-thought (CoT)** prompting asks for those steps in the visible
reply. **Reasoning effort** ([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md))
makes the model write them as hidden **reasoning tokens** instead. Either way you pay for the thinking.

> **Coming from Software Engineering?** CoT is code that names its intermediate variables instead of one
> nested expression: each named step is something the next can build on, and something you can read when
> the result is wrong.

## How it works

### 1. Work it by hand

A **lease** is a worker's hold on a job until a deadline. Each heartbeat pushes the deadline to `now + 300`.
Orbit's leases doc traces it:

```mermaid
sequenceDiagram
    participant W1 as Worker 1
    participant B as Broker
    participant W2 as Worker 2
    W1->>B: t=0 claim the job, lease until 300
    W1->>B: t=90 last heartbeat, lease until 390
    Note over W1: t=115 frozen for 290 s
    Note over B: t=390 the deadline passes
    W2->>B: t=391 claim the same job
    W1->>B: t=405 heartbeats resume, too late
```

Three steps: find the last heartbeat before the freeze (t=90), add the lease (390), and compare with the
time the worker wakes (115 + 290 = 405). No step is hard. The trap is the one-step shortcut: 290 is less
than 300, so "no". It forgets that the deadline counts from the last heartbeat, 25 seconds before the
freeze began.

### 2. Ask for the steps (CoT at effort `none`)

At effort `none` the model does no hidden thinking, so the prompt is the only lever.

| | Instructions |
|---|---|
| Plain | Reply with one line only: 'Final answer: yes' or 'Final answer: no'. |
| CoT | Work through it step by step, tracking the lease deadline. Then end with one line: 'Final answer: yes' or 'Final answer: no'. |

The plain reply is about 6 tokens and often wrong. The CoT reply is about 140 tokens of working and usually
right (illustrative). Those visible steps are billed as ordinary output.

### 3. Or raise the effort

Keep the plain prompt and set `reasoning={"effort": "low"}`: the model thinks in private, then writes the
same one-line reply (illustrative numbers):

| Way | Prompt | Effort | Reasoning tokens | Output tokens | Answer |
|---|---|---|---|---|---|
| Plain | plain | `none` | 0 | about 6 | often "no" |
| CoT | CoT | `none` | 0 | about 140 | usually "yes" |
| Effort | plain | `low` | about 190 | about 196 | "yes" |

Above `none`, drop the CoT text: OpenAI's reasoning guide advises a goal and an output format "without
prescribing every intermediate step" (⚠ verify against current docs). Across turns, keep the `reasoning`
items from `response.output` in your history ([Day 8](../Day_008_messages_and_state/messages_and_state.md)); with `store=False`, send their
`encrypted_content` back unchanged.

### 4. Hidden tokens bill as output

You never see the reasoning, but `usage` counts it. Here is a medium-effort call (illustrative):

```json
{"input_tokens": 120,
 "output_tokens": 700,
 "output_tokens_details": {"reasoning_tokens": 640}}
```

```mermaid
flowchart LR
    O["output_tokens: 700, all billed"] --> R["reasoning_tokens: 640, hidden"]
    O --> V["visible reply: 60"]
```

`output_tokens` is the total; `reasoning_tokens` is a breakdown of it. So [Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md)'s
formula doesn't change: (120 × $0.10 + 700 × $0.50) / 1M = $0.000362 on gpt-6-luna (prices as of
2026-11; verify). Nine tokens in ten are thinking you never read.

> **Watch out:** Don't add `reasoning_tokens` to `output_tokens`: they're already inside it. Adding them
> again reports $0.000682 for this call, nearly double the real bill.

### 5. Pull out the final answer

A CoT reply is paragraphs of working, and your code needs one value. Ask for a fixed last line, then read
the **last** match.

| Method | Reads from "…from t=115, no heartbeats arrive … Final answer: yes" | Result |
|---|---|---|
| First "yes" or "no" anywhere | "no heartbeats arrive" | `no` (wrong) |
| Last `Final answer:` line | "Final answer: yes" | `yes` |

## When to use it

```mermaid
flowchart TD
    T{"Does the answer need several steps?"} -->|"no: lookup, label, chat"| N["Effort none, plain prompt"]
    T -->|"yes"| S{"Must you stay at effort none?"}
    S -->|"yes: sampling, fastest first token"| C["Effort none plus a CoT prompt"]
    S -->|"no"| L["Effort low or medium, plain prompt"]
```

Stay at `none` when you need sampling settings, which work only there, or the fastest first token. Otherwise
pick the lowest effort that passes your checks.

## The code

```python
# script_id: day_011_reasoning_cot/three_ways
# run: needs key · uv add "openai>=3.46,<4"
import os
import re

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
INPUT_PRICE = 0.10  # gpt-6-luna, USD per 1M tokens (as of 2026-11; verify)
OUTPUT_PRICE = 0.50  # reasoning tokens bill at this price too

QUESTION = (
    "Orbit settings: lease_seconds=300, heartbeat_seconds=30. Each "
    "heartbeat renews the lease to now + 300 s. A worker claims a job "
    "at t=0 and heartbeats every 30 s. At t=115 it freezes and sends no "
    "heartbeats for 290 s. Can another worker claim the job and run it "
    "a second time?"
)
ENDING = "'Final answer: yes' or 'Final answer: no'."
PLAIN = "Reply with one line only: " + ENDING
COT = ("Work through it step by step, tracking the lease deadline. "
       "Then end with one line: " + ENDING)
WAYS = [("plain", PLAIN, "none"), ("cot", COT, "none"),
        ("effort", PLAIN, "low")]


def final_answer(text: str) -> str | None:
    """The word after the last 'Final answer:', or None."""
    # \W* lets Markdown through, as in '**Final answer:** yes'
    found = re.findall(r"final answer\W*:\W*(\w+)", text, re.IGNORECASE)
    return found[-1].lower() if found else None


client = OpenAI()
for name, instructions, effort in WAYS:
    resp = client.responses.create(
        model=MODEL,
        instructions=instructions,
        input=QUESTION,
        reasoning={"effort": effort},
        max_output_tokens=25_000,  # room for reasoning plus the answer
    )
    usage = resp.usage
    hidden = usage.output_tokens_details.reasoning_tokens
    # output_tokens already includes the hidden reasoning tokens
    cost = (usage.input_tokens * INPUT_PRICE
            + usage.output_tokens * OUTPUT_PRICE) / 1_000_000
    answer = final_answer(resp.output_text)  # None if the cap cut it off
    print(f"{name:<6} effort={effort:<4} answer={answer}  "
          f"right={answer == 'yes'}  output={usage.output_tokens:>4}  "
          f"reasoning={hidden:>4}  ${cost:.6f}")
```

```text
Output pending: filled from a recorded run.
```

Read `right` first, then compare `output` and `reasoning`: the CoT row's tokens are all visible, the effort
row's are mostly hidden. Run it a few times, since one question proves little.

Cost: well under $0.01 on gpt-6-luna for all three calls, about 100 tokens in each at $0.10 per 1M and a few
hundred out at $0.50 per 1M (prices as of 2026-11; verify at the
[pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A reasoning call reports output_tokens=700 and output_tokens_details.reasoning_tokens=640. How many output tokens are you billed for?",
   "options": ["60, the visible reply", "700", "1,340, the output plus the reasoning"],
   "answer": 1, "why": "reasoning_tokens is a breakdown of output_tokens, not an extra. All 700 bill at the output price, hidden or not."},
  {"q": "A team adds \"think step by step\" to calls that already run at effort medium. Accuracy stays the same and the bill goes up. What's the likely reason?",
   "options": ["The model already reasons in hidden tokens, so the visible steps pay for thinking twice", "CoT prompts only work on older models", "Effort medium ignores the instructions"],
   "answer": 0, "why": "Above effort none the model thinks before it answers. Ask for the output format and let effort do the work."},
  {"q": "Your scorer takes the first \"yes\" or \"no\" in a model's step-by-step reply, and its accuracy is far below what you see reading the replies. What's the likely cause?",
   "options": ["The model is guessing", "The scorer grabs a word from the working, not the answer", "The temperature is too high"],
   "answer": 1, "why": "Working is full of stray words like \"no heartbeats arrive\". Ask for a fixed last line, such as 'Final answer: yes', and read the last match."}
]}
```

<details><summary>Go deeper: self-consistency (majority vote)</summary>

**Self-consistency** asks the same question several times and keeps the most common final answer. Wrong
chains of reasoning tend to disagree with each other, while right ones agree, so a vote filters out
one-off slips. Five samples of one question (20% off $100, then 10% off the new price):

| Sample | Raw answer | After normalizing |
|---|---|---|
| 1 | `$72` | 72 |
| 2 | `72` | 72 |
| 3 | `70` | 70 |
| 4 | `72.0` | 72 |
| 5 | `72 dollars` | 72 |

Normalize before you count. To a `Counter`, the five raw strings are five different answers, each with one
vote. After normalizing, 72 wins with 4 of 5. That share, the **agreement**, is a signal too: a low share
means the question is hard or unclear, and worth sending to a human.

Two limits: five samples cost five calls, and the vote helps only where single answers flip. On questions
the model already gets right, it adds nothing; where answers do flip, effort `low` is often the cheaper fix.

</details>

## Next

Every script so far builds its own client, copies its own cost helper and has no retries;
[Day 12: The OpenAI SDK in Production Code](../Day_012_openai_sdk_production/openai_sdk_production.md)
turns that into one wrapper that every later call goes through.
