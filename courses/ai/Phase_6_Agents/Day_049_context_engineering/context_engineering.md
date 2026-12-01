# Context Engineering

An agent that reads Orbit issue #227 re-sends its 8,605 words of logs on every later call. Three tool calls in, that one result is 32,781 of the 34,754 tokens in the request. The bill climbs, the [Day 48](../Day_048_first_agent/first_agent.md) token budget ends the run early, and the model hunts for two symptoms in a pile of logs.

## The big picture

```mermaid
flowchart TD
    R["A tool returns a huge result"] -->|"cap it"| P["First page + a reference"]
    P --> C["Before each model call: count the tokens"]
    C --> F{"Over the context budget?"}
    F -->|no| S["Send the list"]
    F -->|yes| CL["Clear old tool results"]
    CL --> F2{"Still over?"}
    F2 -->|no| S
    F2 -->|"yes"| CO["Compact: summarize the old middle"]
    CO --> S
```

**Context engineering** is choosing what goes into the model's window on every call. Your code counts the item list against a **context budget**: the input tokens you allow, which is your window minus an **output reserve** kept free for reasoning and the answer. Over budget, it applies the cheapest fix first. [Day 5](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md) covers why a smaller context also gives better answers (context rot).

> **Coming from Software Engineering?** Clearing and fetch by reference are both lazy loading: the model gets a pointer it can follow (repeat the call, read the next page), not the whole blob.

## How it works

### 1. A budget by hand

Pick your own window. It's a cost and quality choice, far below gpt-6-luna's 1,050,000 tokens.

| Part | Tokens |
|---|---|
| Your window | 50,000 |
| Output reserve, sent as `max_output_tokens` | − 25,000 |
| **Context budget: all the input** | **25,000** |

The reserve follows Day 5's advice to leave at least 25,000 for the reply. Instructions, tool specs, the task and every call and result come out of the other 25,000.

### 2. Count before you cut

Count each item as the JSON you send, with `o200k_base` as in [Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md). Here is the #227 run after three tool calls:

| Item | Tokens |
|---|---|
| The task | 20 |
| Three `function_call` items | 105 |
| `get_issue(227)`: the log | 32,781 |
| `get_doc("broker-postgres")` | 1,404 |
| `get_issue(87)` | 444 |

That's 34,754 tokens, 9,754 over budget, and one result is 94% of it. Each count includes the item's JSON, so the log's text alone is 32,444. The count is approximate; `client.responses.input_tokens.count` gives the exact one and takes the same input as `create`.

### 3. Clear old tool results

Once the model has acted on a result, replace its text with a placeholder that names the call. Keep the last 2 results whole. Before and after:

```json
{"type": "function_call_output", "call_id": "call_1",
 "output": "Postgres broker: ~5 s pickup latency spikes ... (32,444 tokens)"}

{"type": "function_call_output", "call_id": "call_1",
 "output": "[cleared: get_issue({\"issue_id\": 227}) returned 32,444 tokens; call again to re-read]"}
```

The request drops from 34,754 tokens to 2,021. Clearing changes the prompt from that item on, so the prompt cache ([Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md)) misses from there. That's why you clear only when over budget.

> **Watch out:** Never delete items to make room. Drop the oldest `function_call` and its result has no call; OpenAI lists a missing or mismatched `call_id` as a common error, so edit the text and keep every item.

### 4. Fetch big results by reference

Clearing can't help the call right after `get_issue(227)`. The log is the newest result, so it's among the last 2 kept, and alone it's 32,781 tokens, over budget. So cap every tool result at about 1,500 tokens, keep the full text on your side, and give the model a `read_more` tool you write.

```mermaid
sequenceDiagram
    participant M as Model
    participant A as Your code
    participant S as Result store
    M->>A: get_issue(227)
    A->>S: keep all 32,444 tokens as get_issue-1
    A-->>M: first 1,500 tokens + "30,944 more: read_more"
    M->>A: read_more("get_issue-1", offset=1500)
    A->>S: get tokens 1,500 to 3,000
    S-->>A: the page
    A-->>M: the next page
```

The model pays for the pages it asks for, not the 30,944 tokens it never reads.

### 5. Compact: summarize the old middle

A long run piles up many small calls and results, and clearing them saves little. **Compaction** replaces the old middle of the list with one note, written by a summarizer call.

```mermaid
flowchart LR
    T["Task: kept word for word"] --> N["Next request"]
    O["Steps 1 to 20: one summary note"] --> N
    L["Last 2 calls and results: kept"] --> N
```

A note like this one (illustrative) replaces the old steps:

```text
[Notes on steps 1-20]
#227 shows two symptoms: listener resets at night, NOTIFY missed under load.
broker-postgres: "LISTEN/NOTIFY can miss events under load"; a 5 s poll catches up.
#87 (open) reports the same load symptom.
```

Tell the summarizer to copy issue numbers, doc ids and error codes exactly, because a fact it drops is gone. Cut only between pairs, never between a call and its result. OpenAI can also compact on the server: `context_management=[{"type": "compaction", "compact_threshold": N}]` on `responses.create` returns an opaque `compaction` item once the context passes N tokens.

## When to use it

| You see | Do | What it costs |
|---|---|---|
| The list is under budget | Nothing | Nothing; every edit costs a cache miss |
| Old results the model has acted on | Clear them | No model call; a repeat call if it needs one again |
| One new result over budget on its own | Fetch it by reference | A `read_more` tool and a store |
| A long run of many small items | Compact | One summarizer call; facts it drops are lost |

## The code

```python
# script_id: day_049_context_engineering/clear_old_results
# run: runs · uv add tiktoken
import json
import os
from pathlib import Path

import tiktoken

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
enc = tiktoken.get_encoding("o200k_base")  # approximate for gpt-6 (Day 4)

def count_tokens(items):  # each item as the JSON the API receives
    return sum(len(enc.encode(json.dumps(i))) for i in items)

def paired(items):  # each call_id twice: once on the call, once on its result
    ids = [i["call_id"] for i in items if "call_id" in i]
    return all(ids.count(c) == 2 for c in ids)

class ContextManager:
    def __init__(self, window, reserve, keep_last=2):
        self.budget = window - reserve  # what's left for input
        self.keep_last = keep_last

    def fit(self, items):
        if count_tokens(items) <= self.budget:
            return items
        out = [dict(i) for i in items]  # copies: the caller's list stays whole
        calls = {i["call_id"]: i for i in out
                 if i.get("type") == "function_call"}
        results = [i for i in out if i.get("type") == "function_call_output"]
        for r in results[: -self.keep_last]:
            call = calls[r["call_id"]]  # edit the text; keep the item
            size = len(enc.encode(r["output"]))
            r["output"] = (f"[cleared: {call['name']}({call['arguments']}) "
                           f"returned {size:,} tokens; call again to re-read]")
        return out

# stand-in: a Day 48 run on #227, its tools answered from the Orbit files
lines = (DATA_DIR / "issues" / "issues.jsonl").read_text(encoding="utf-8")
ISSUES = {r["id"]: r["title"] + "\n\n" + r["body"]
          for r in map(json.loads, lines.splitlines())}
DOC = (DATA_DIR / "docs" / "broker-postgres.md").read_text(encoding="utf-8")
steps = [("get_issue", {"issue_id": 227}, ISSUES[227]),
         ("get_doc", {"doc_id": "broker-postgres"}, DOC),
         ("get_issue", {"issue_id": 87}, ISSUES[87])]
items = [{"role": "user", "content": "Orbit issue #227: a known issue?"}]
for n, (name, args, output) in enumerate(steps, 1):
    items.append({"type": "function_call", "call_id": f"call_{n}",
                  "name": name, "arguments": json.dumps(args)})
    items.append({"type": "function_call_output", "call_id": f"call_{n}",
                  "output": output})

cm = ContextManager(window=50_000, reserve=25_000)
fitted = cm.fit(items)
print(f"budget {cm.budget:,} | before {count_tokens(items):,} tokens"
      f" | after {count_tokens(fitted):,} | paired: {paired(fitted)}")
print("call_1 result now:", fitted[2]["output"])
print("delete the oldest call instead, paired:", paired(items[:1] + items[2:]))
```

```text
budget 25,000 | before 34,754 tokens | after 2,021 | paired: True
call_1 result now: [cleared: get_issue({"issue_id": 227}) returned 32,444 tokens; call again to re-read]
delete the oldest call instead, paired: False
```

Clearing takes the #227 run from 34,754 tokens to 2,021, and every call keeps its result. Deleting the oldest call instead breaks a pair. R3's version works on LangChain messages: `ContextManager` in `atlas/context.py` in [the R3 folder](../../releases/r3/).

## Quick check

```toy quiz
{"questions": [
  {"q": "To save tokens, an agent deletes the oldest items from its input list. The next call fails with an error about a call_id. What's the likely cause?",
   "options": ["The model can't read tool results older than two steps", "A deleted function_call left its result with no matching call", "The input grew past the context window"],
   "answer": 1, "why": "Every function_call_output needs its function_call with the same call_id. Edit old results' text instead of deleting items."},
  {"q": "An agent's first tool call returns a 33,000-token log, and its input budget is 25,000. It clears all but the last 2 tool results. Why is the next call still over budget?",
   "options": ["The log is the newest result, so clearing keeps it", "Clearing only works after compaction", "The output reserve counts the log twice"],
   "answer": 0, "why": "Clearing only touches old results. A new result that's too big on its own needs a capped first page plus a reference the model can read more from."},
  {"q": "After a long agent run is compacted, the agent starts working on a different problem from the one it was given. What's the likely cause?",
   "options": ["The compaction note cost too many tokens", "The task was summarized along with the old steps", "Its last two tool results were kept"],
   "answer": 1, "why": "A paraphrased task drifts. Keep the task word for word and summarize only the old middle of the list."}
]}
```

## Next

Every fix here forgets: once a run ends, what the agent learned is gone. [Day 50: Memory for Agents](../Day_050_agent_memory/agent_memory.md) keeps it across runs.
