# Planning & Re-planning

Ask a loop agent three things at once, and it sometimes answers two and forgets the third.
Issue #223 needs a past issue like it, the docs rule for leases, and a fix for a job with
`lease_seconds=300` and `heartbeat_seconds=120`. The [Day 48 loop](../Day_048_first_agent/first_agent.md)
picks each move fresh, so nothing tracks which parts are done, and nothing says what to do when one fails.

## The big picture

```mermaid
flowchart TD
    T["Task: issue #223"] --> P["make_plan(): the model writes the steps as data"]
    P --> R["Your code runs the next step"]
    R --> W{"Did the step work?"}
    W -->|yes| L{"Steps left?"}
    L -->|yes| R
    L -->|no| A["One model call writes the answer"]
    W -->|no| N["replan(): the model rewrites the steps not yet done"]
    N --> R
```

In **plan-and-execute**, one model call writes a **plan**, a short list of steps as data, and your code runs
the steps in order. **Re-planning** means asking for a new plan for the unfinished part when a step fails,
while keeping every result already found. The model is called to plan, to re-plan and to answer, not
before every move.

> **Coming from Software Engineering?** A plan is `terraform plan` for an agent: you can read, check and
> store the steps before any of them runs, and nothing has run yet if you reject them.

## How it works

### 1. A plan by hand

Here is the plan you'd write for #223 on paper. Each step names one tool and its input.

| # | Goal | Tool and input |
|---|---|---|
| 1 | Find a past issue like #223 | `search_issues("runs twice ORB-1101")` |
| 2 | Find the docs rule for leases and heartbeats | `search_docs("lease heartbeat")` |
| then | Propose a fix from both results | one model call |

The steps are small enough to check one at a time: step 1 either names a past issue or it doesn't.

### 2. The plan as data

The model writes that table as JSON, using [Day 16's structured output](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md):
a Pydantic `Plan` passed to `client.responses.parse(text_format=Plan)`.

```json
{"steps": [
  {"tool": "search_issues", "arg": "runs twice ORB-1101"},
  {"tool": "search_docs", "arg": "lease heartbeat"}
]}
```

Atlas has three tools: `search_issues`, `search_docs` and `read_doc`, which reads one doc page by its id.
The schema types `tool` as a `Literal` of those three names, so the model can't plan a tool you don't have. Because the plan is data, your code can print it, cap its length and store it next to the run.

### 3. Run it step by step

```mermaid
sequenceDiagram
    participant C as Your code
    participant M as Model
    participant T as Tools
    C->>M: make_plan(task)
    M-->>C: Plan: 2 steps
    C->>T: step 1: search_issues
    T-->>C: issue 176, same ORB-1101 cause
    C->>T: step 2: search_docs
    T-->>C: nothing: the docs index is down
    Note over C: step 2 failed
```

No model call sits between steps 1 and 2: your code takes the next step and runs it. Here a step fails
when its tool returns nothing; a fuller version also counts an error result ([Day 37](../../Phase_4_Tools_and_MCP/Day_037_robust_tool_execution/robust_tool_execution.md)).

### 4. Re-plan only when a step fails

```mermaid
flowchart TD
    S1["Step 1: search_issues, done: #176, doc id troubleshooting-duplicates"]
    S2["Step 2: search_docs, FAILED: returned nothing"]
    S1 --> R["replan(): the task, step 1's result, what failed"]
    S2 --> R
    R --> N["New step: read_doc('troubleshooting-duplicates')"]
    N -->|"works"| A["Answer: raise lease_seconds, heartbeat_seconds 30"]
```

The re-planner sees step 1's result, so its new step reads the doc that #176 pointed to. Step 1 never
runs again: finished results are kept, and only the rest of the plan is rewritten.

> **Watch out:** Cap the re-plans (two here) and tell the re-planner what failed. Otherwise it can plan
> the same broken call again and again, paying a model call each time.

## When to use it

| The task | Use | Why |
|---|---|---|
| The same steps every time | a fixed workflow ([Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md)) | code is cheaper and more predictable than any plan |
| One or two lookups | the Day 48 loop | a plan adds calls and no quality |
| One hard question, little tool use | the loop at higher reasoning effort ([Day 11](../../Phase_2_Building_with_LLM_APIs/Day_011_reasoning_cot/reasoning_cot.md)) | the model plans in private; no new code |
| Three or more parts the loop skips | plan and re-plan | each part is tracked, and a failure has one place to recover |

Illustrative numbers: on three multi-part Orbit issues, the plan's replies made 78% of the points a good
reply needs, and the loop's 56%. On two one-lookup issues, both scored the same, and the plan cost 2.5 times
as much.

## The code

```python
# script_id: day_051_planning_replanning/plan_and_replan
# run: needs key · uv add openai pydantic
import os
from typing import Literal
from openai import OpenAI
from pydantic import BaseModel
MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
client = OpenAI()
TASK = ("Orbit issue #223: a 20-minute job runs twice, ORB-1101, lease 300 s, "
        "heartbeat 120 s. Find a past issue and the docs rule; propose a fix.")
# stand-in tools: typed-in results; R3 searches the real tracker
ISSUE_176 = ("#176: export job ran twice, ORB-1101, heartbeat 240 s vs "
             "lease 300 s. Docs: troubleshooting-duplicates")
DOCS = {"troubleshooting-duplicates": "Set lease_seconds above the slowest "
        "job, and heartbeat_seconds = 30 (at most a third of the lease)."}
TOOLS = {
    "search_issues": lambda q: ISSUE_176 if "twice" in q.lower() else "",
    "search_docs": lambda q: "",  # fails every time: the index is down
    "read_doc": lambda doc_id: DOCS.get(doc_id, ""),
}

class Step(BaseModel):
    tool: Literal["search_issues", "search_docs", "read_doc"]
    arg: str  # the query, or the exact doc id for read_doc
class Plan(BaseModel):
    steps: list[Step]

def make_plan(task, notes=""):
    resp = client.responses.parse(
        model=MODEL, input=task + notes, text_format=Plan,
        instructions="Plan 1-4 tool steps. read_doc needs an exact doc id.")
    if resp.output_parsed is None:  # refused, or stopped before any JSON (D16)
        raise RuntimeError(f"no plan: {resp.status}")
    return resp.output_parsed.steps

def replan(task, done, failed):
    notes = (f"\n\nDone; keep these results: {done}\nFailed, returned "
             f"nothing: {failed.tool}({failed.arg!r}). Plan only what's left.")
    return make_plan(task, notes)

def run(task, max_replans=2):
    steps = make_plan(task)
    done = []  # results of finished steps, kept across re-plans
    while steps:
        step = steps.pop(0)
        result = TOOLS[step.tool](step.arg)
        print(f"{step.tool}({step.arg!r}) -> {result or 'FAILED'}")
        if result:
            done.append(result)
        elif max_replans > 0:
            max_replans -= 1
            steps = replan(task, done, step)
            print(f"re-plan: {[s.tool for s in steps]}")
        else:
            return f"[partial: re-plan cap] found so far: {done}"
    reply = client.responses.create(
        model=MODEL, input=f"{task}\n\nFindings: {done}\n\nPropose a fix.")
    return reply.output_text

print(run(TASK))
```

```text
Output pending: filled from a recorded run.
```

What to look for: `search_docs` prints `FAILED`, a `re-plan: ['read_doc']` line follows, and the
search for past issues doesn't run again. The answer raises `lease_seconds` and brings
`heartbeat_seconds` to 30.

Cost: under $0.01 on gpt-6-luna, three calls (prices as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A plan-and-execute agent's docs search fails. Each re-plan runs the same search again, five times in a row. What is missing?",
   "options": ["A larger model for the planner", "A cap on re-plans, and the failed call shown to the re-planner", "More steps in the first plan"],
   "answer": 1, "why": "Told what failed, the re-planner can route around it; the cap stops the loop when it can't."},
  {"q": "Step 3 of a 4-step agent plan fails, and the re-plan starts again from step 1. What went wrong?",
   "options": ["The re-planner wasn't given the finished results to keep", "The plan schema had too few fields", "The step budget was too small"],
   "answer": 0, "why": "Re-planning rewrites only the unfinished part; finished results are kept, not paid for twice."},
  {"q": "Support questions that need one docs lookup cost 2.5 times as much with a planner and score the same. What should handle them?",
   "options": ["A planner with more steps", "A plain agent loop, or a fixed workflow", "A planner at higher effort"],
   "answer": 1, "why": "A plan pays off on tasks with several parts; for one lookup it is overhead."}
]}
```

<details><summary>Go deeper: when a step's input depends on an earlier result</summary>

Here each step's input is fixed when the plan is written. That breaks when step 2 needs something only
step 1 can find, like the doc id #176 named. Above, the re-plan covered that gap, but only because step 2
failed first.

The fuller version gives each step a goal instead of a fixed input, and runs it as a small Day 48 loop
with a tight budget (say 4 model calls). The step's loop sees the results of earlier steps, so it picks its
own query. You keep the plan's tracking and recovery point, and each step keeps the loop's flexibility.
The cost is more model calls per step, so measure it on your tasks before adopting it.

</details>

## Next

Each step here searches once, with a query fixed in the plan. In
[Day 52: Agentic RAG: Search as a Tool](../Day_052_agentic_rag/agentic_rag.md), the agent searches again
when the first results fall short.
