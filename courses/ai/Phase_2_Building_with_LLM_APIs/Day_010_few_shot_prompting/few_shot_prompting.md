# Few-Shot Prompting

Twenty of the 63 questions in Orbit's tracker have an error code in the title. One is #125: "ORB-1102 WorkerHeartbeatLost during CPU-heavy jobs: is the worker broken?" With instructions alone, a model can reply `Bug.`, which is wrong twice: the maintainers filed it as a question, and your code expects a bare lowercase label.

## The big picture

```mermaid
flowchart TD
    I["Instructions: four labels, reply rule"] --> S["4 shots: an issue, then its label"]
    S --> Q["Query: the new issue"]
    Q --> M["Model"]
    M -->|"copies the shots' labels and format"| A["question"]
    S -.->|"sent again on every call"| T["Input tokens you pay for"]
```

**Zero-shot** means instructions only. A **shot** is one solved example: an input and the answer you want. A **few-shot** prompt puts a few shots between the instructions and the new input; four shots make it 4-shot. The model isn't retrained: it copies the shots for this one call, so every call pays for them again.

> **Coming from Software Engineering?** Zero-shot is a function with a docstring; few-shot adds doctest examples under it. Readers, human or model, follow the examples more closely than the prose.

## How it works

### 1. Label four issues by hand

Cover the Label column and try these four real Orbit issues yourself: bug, question, feature or docs?

| Issue | Label | Why |
|---|---|---|
| #1 2.8.0: `--concurrency` flag is ignored when ORBIT_CONCURRENCY is set | bug | Orbit does the wrong thing |
| #113 orbit doctor fails: heartbeat_seconds (120) <= lease_seconds (300) / 3 | question | `orbit doctor` is right; the user needs the rule |
| #5 Dashboard: sign in with SSO (OIDC) instead of a token URL | feature | It asks for new behaviour |
| #8 Quickstart uses `send_receipt.delay(...)`, which doesn't exist | docs | The fix belongs in the docs |

#113 is the one that teaches. Its title reads like a failure, but Orbit works as designed: `orbit doctor` warns when the heartbeat is more than a third of the lease. Once you've seen it, you'd call #125 a question too. One shot settles a boundary the instructions left open.

### 2. Shape the prompt: instructions, shots, query

```text
instructions:  Label one Orbit issue: bug, question, feature or docs.
               Reply with the label only.
input:  user       2.8.0: `--concurrency` flag is ignored when …
        assistant  bug
        user       orbit doctor fails: heartbeat_seconds (120) <= …
        assistant  question
        …          two more pairs: feature, docs
        user       ORB-1102 WorkerHeartbeatLost during CPU-heavy jobs: …
```

Each shot is a `user` message with an issue and an `assistant` message with its label, as if the model had already answered four times ([Day 8](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md) covers roles). The model copies the bare lowercase word as well as the meaning. When the labels are right and only the format drifts, structured outputs fix it without shots: the API limits the reply to an enum of the four labels ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)).

### 3. Choose and order the shots

```mermaid
flowchart TD
    A["240 labelled Orbit issues"] --> B{"Split first, by id"}
    B -->|"4 hand-picked"| C["Shots: shown to the model"]
    B -->|"10 held out"| D["Test set: scored, never shown"]
    B -->|"226 unused"| E["Spare, for later evals"]
    C -.-|"never cross"| D
```

Give each label one shot, and spend them on boundaries: #113 is a question that reads like a bug. Keep shots short, in the exact format you want back, and in a fixed order: models can lean toward the last shot's label, so a reshuffle can change results. With many labels or long inputs, pick the shots closest to each query instead; [Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md) shows how to measure "closest".

The **held-out set**, or test set, is the issues you score on and never show. **Accuracy** is the share of them the model labels right ([Primer A12](../../Appendix_Primers/A12_eval_metrics_basics.md)).

> **Watch out:** A shot that's also in the test set has its answer in the prompt, so accuracy looks better than it will on new issues. Split by id before you pick a single shot.

### 4. Count what the shots cost

The model sees each issue's title and the first 300 characters of its body. Here's what that costs per call on `gpt-6-luna`, at $0.10 per 1M input tokens (as of 2026-11; verify):

| Prompt | Input tokens per call | Input cost per 1M calls |
|---|---|---|
| Zero-shot: instructions and query | about 154 | about $15 |
| 4-shot: plus four shots of about 100 tokens each | about 552 | about $55 |

The four shots are over 70% of each 4-shot call, and you pay for them every time. Counts come from `tiktoken`'s `o200k_base`, which only approximates GPT-6 ([Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md)). Keep instructions and shots first and the query last: that identical prefix is what prompt caching discounts once it passes 1,024 tokens ([Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md)).

## The code

The same 10 held-out issues, labelled zero-shot and then 4-shot. Effort is pinned at `none` ([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md)), so the shots are the only change.

```python
# script_id: day_010_few_shot_prompting/zero_vs_few_shot
# run: needs key · uv add "openai>=3.46,<4"
import json
import os
from pathlib import Path
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
RULES = (
    "Label one GitHub issue for Orbit, a Python background-jobs library.\n"
    "bug: Orbit behaves wrongly. question: Orbit works as designed and "
    "the user asks how or why. feature: a request for new behaviour. "
    "docs: the documentation is wrong or missing.\n"
    "Reply with the label only.")
SHOT_IDS = [1, 113, 5, 8]  # bug, question, feature, docs
TEST_IDS = [6, 7, 11, 12, 18, 32, 33, 34, 95, 125]  # held out: never shots

lines = (DATA_DIR / "issues" / "issues.jsonl").read_text("utf-8").splitlines()
ISSUES = {issue["id"]: issue for issue in map(json.loads, lines)}
client = OpenAI()

def text(issue: dict) -> str:  # what the model sees
    return issue["title"] + "\n\n" + issue["body"][:300]

def gold(issue: dict) -> str:  # the maintainers' label, e.g. "type:bug"
    types = [lab for lab in issue["labels"] if lab.startswith("type:")]
    return types[0].removeprefix("type:")

def shots(ids: list[int]) -> list[dict]:  # each shot: the issue, then its label
    messages = []
    for i in ids:
        messages.append({"role": "user", "content": text(ISSUES[i])})
        messages.append({"role": "assistant", "content": gold(ISSUES[i])})
    return messages

def run(name: str, shot_ids: list[int]) -> None:
    right = 0
    tokens = 0
    for i in TEST_IDS:
        query = {"role": "user", "content": text(ISSUES[i])}
        resp = client.responses.create(
            model=MODEL, instructions=RULES, reasoning={"effort": "none"},
            input=[*shots(shot_ids), query])
        reply = resp.output_text.strip()
        if reply == gold(ISSUES[i]):  # exact: "Bug." counts as wrong
            right += 1
        tokens += resp.usage.input_tokens
        print(f"  #{i:<4} gold {gold(ISSUES[i]):9} reply {reply!r}")
    print(f"{name}: accuracy {right}/{len(TEST_IDS)}, "
          f"{tokens // len(TEST_IDS)} input tokens per call")

run("zero-shot", [])
run("4-shot", SHOT_IDS)
```

```text
Output pending: filled from a recorded run.
```

Compare the two summary lines: accuracy should rise, and input tokens should grow about 3.6 times, as step 4 estimated. Then read the reply column: a 4-shot reply should be a bare lowercase label, copied from the shots.

Cost: well under $0.01 on gpt-6-luna, 20 calls and about 7,000 input tokens at $0.10 per 1M (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An issue classifier with instructions only replies \"Bug.\" and labels most questions that contain an error code as bugs. Which change is most likely to fix both problems?",
   "options": ["A longer paragraph of instructions", "A few labelled examples, including a question with an error code in it", "A bigger model"],
   "answer": 1, "why": "Shots show where a boundary sits and what a reply looks like. The model copies both the label and the bare format."},
  {"q": "A 4-shot classifier scores 100% in testing but much lower on new issues. Its four shots are also in the test set. What went wrong?",
   "options": ["The shots leaked: their answers were in the prompt", "Four shots is too few", "The model changed between runs"],
   "answer": 0, "why": "Shots must come from issues you never score on. Otherwise those test cases check copying, not labelling."},
  {"q": "A classifier picks the right label every time but writes it as \"Bug.\", \"BUG\" or \"bug\". What's the cheapest fix?",
   "options": ["Add more shots", "Structured outputs with an enum of the labels", "Fine-tune the model"],
   "answer": 1, "why": "Only the format is wrong. The API can enforce the label set without paying for shot tokens on every call."}
]}
```

<details><summary>Go deeper: how many shots?</summary>

There is no best number of shots in general, so measure it on your data. Score k shots, for k = 0, 1, 2, 4 and 8, on the same held-out set, then pick the smallest k whose accuracy is within noise of the best.

Ten issues can't tell close values of k apart: one issue is 10 points of accuracy. Use at least 40 held-out issues for a sweep, where one issue is 2.5 points. [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md) builds a proper eval set.

Three things to expect:

- **Fewer shots than labels** leaves some labels unseen. With k = 2 here (a bug and a question), feature and docs get no example, and accuracy often dips.
- **Cost grows with k.** Each shot here adds about 100 input tokens to every call, so k = 8 costs about twice what k = 4 does in shots.
- **Gains flatten.** Past one or two shots per label, extra shots mostly repeat what the model has already seen.

Re-run the sweep when you change models. Shots tuned for one model don't always carry over to the next.

</details>

## Next

Shots show the model what answer you want, not how to work out an answer that takes several steps; [Day 11: Reasoning: Chain-of-Thought & Reasoning Models](../../Phase_2_Building_with_LLM_APIs/Day_011_reasoning_cot/reasoning_cot.md) covers that.
