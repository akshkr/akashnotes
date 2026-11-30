# Your First Agent: The Loop, Stop Conditions & Budgets

Issue #223 says a 20-minute video job runs twice, with ORB-1101 in the logs. Atlas must search past issues, and each next step depends on what turns up, so nobody can write the steps down in advance. Hand that choice to the model, and it can also keep searching forever, on your bill.

## The big picture

```mermaid
flowchart TD
    T["Task: is #223 a known issue?"] --> C{"Your code: over a limit?"}
    C -->|no| M["Model picks the next step"]
    M -->|"calls a tool"| R["Your code runs it and adds the result"]
    R --> C
    M -->|"answers"| A["Answer"]
    C -->|yes| P["Partial result: what it found so far"]
```

An **agent** is a loop in which the model picks the next tool until it decides to answer. The model chooses *what* happens next; your code decides *when it ends*, using **stop conditions**, rules checked before every model call. Each enforces a **budget**: 5 model calls, 20,000 tokens, 60 seconds. When you can write the steps down, a [Day 41 workflow](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md) is cheaper.

## How it works

### 1. One run by hand

Atlas gets two tools, `search_issues` and `get_issue`. Each model call is one **step**.

```mermaid
sequenceDiagram
    participant M as Model
    participant A as Your code
    participant T as Tools
    A->>M: step 1: task + 2 tools
    M-->>A: call search_issues("runs twice ORB-1101")
    A->>T: search_issues
    T-->>A: ids and titles of issues 4 and 176
    A->>M: step 2: history + the result
    Note over M: only 176's title names ORB-1101
    M-->>A: call get_issue(176)
    A->>T: get_issue(176)
    T-->>A: lease expiry, and the fix
    A->>M: step 3: history + issue 176
    M-->>A: answer: same cause as issue 176
```

Your code chose none of these steps: each came from the model's last reply. In production, record each step as a span so you can replay the run ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)).

### 2. The loop keeps every item

This is the [Day 35 tool loop](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md), run until the model stops asking. Its state is one growing list, sent in full on every call. After step 1:

```json
[
  {"role": "user", "content": "Orbit issue #223: ... Known issue?"},
  {"type": "function_call", "call_id": "call_1", "name": "search_issues",
   "arguments": "{\"query\": \"runs twice ORB-1101\"}"},
  {"type": "function_call_output", "call_id": "call_1",
   "output": "{\"4\": \"Monthly statement job runs twice, ...\", \"176\": \"Long nightly export job runs twice: ORB-1101 ...\"}"}
]
```

Your code answers each `function_call` with a `function_call_output` carrying the same `call_id`. A response with no `function_call` items means the model is done.

### 3. Five ways a run ends

```mermaid
stateDiagram-v2
    state "Running: call the model, run its tools" as Running
    state "Done: the answer" as Done
    state "Partial: max_steps" as Steps
    state "Partial: max_tokens" as Tokens
    state "Partial: max_seconds" as Time
    state "Partial: max_errors" as Errors
    [*] --> Running
    Running --> Done: the model answers
    Running --> Steps: 5 model calls made
    Running --> Tokens: next call would pass 20,000 tokens
    Running --> Time: 60 s have passed
    Running --> Errors: 3 tool errors in a row
```

Only the answer is the model's choice; the other four are your code's guards against a stuck run, the bill, a long wait and a broken tool.

> **Watch out:** The check runs between calls, so one slow call can blow past your time limit. Give each call its own `timeout=` as well.

### 4. Budgets: check before the call

Every call re-sends the whole list, so each step costs more than the last (illustrative numbers):

| Step | Tokens (in + out) | Run total | Budget 2,000 |
|---|---|---|---|
| 1 | 700 | 700 | fine |
| 2 | 1,100 | 1,800 | fine |
| 3 | about 1,700 | would be 3,500 | **stop before calling** |

You only learn a call's cost after it returns, so guess: the next call re-sends everything the last one sent, plus more. 1,800 + 1,100 is already over 2,000, so step 3 never runs.

### 5. Return a partial result, not a crash

When a budget ends the run, hand back what the tools found, labelled:

```text
Crash:    BudgetExceeded       (2 paid steps, nothing to show)
Partial:  [partial: max_tokens] found so far: [{4: 'Monthly statement job runs twice, ...',
          176: 'Long nightly export job runs twice: ORB-1101 ...'},
          {'title': 'Long nightly export job runs twice: ...', 'fix': 'lease_seconds 900, heartbeat_seconds 30'}]
```

The caller can show it, retry, or hand it to a person.

## Try it

```toy flow-stepper
{"title": "Find the budget that lets the run finish",
 "hint": "One run on #223. Token counts are estimates, not measured.",
 "actors": ["model", "your code", "tools"],
 "steps": [
  {"from": "your code", "to": "model", "label": "step 1: task + 2 tools", "tokens": 700, "note": "About 700 tokens, reply included."},
  {"from": "model", "to": "your code", "label": "call search_issues"},
  {"from": "your code", "to": "tools", "label": "search_issues(...)"},
  {"from": "tools", "to": "your code", "label": "ids + titles: 4, 176"},
  {"from": "your code", "to": "model", "label": "step 2: history + result", "tokens": 1100, "note": "It re-sends everything, so it costs more."},
  {"from": "model", "to": "your code", "label": "call get_issue(176)", "note": "Only 176's title names ORB-1101."},
  {"from": "your code", "to": "tools", "label": "get_issue(176)"},
  {"from": "tools", "to": "your code", "label": "lease expiry + fix"},
  {"from": "your code", "to": "model", "label": "step 3: history + 176", "tokens": 1700},
  {"from": "model", "to": "your code", "label": "answer: same as #176"}
 ],
 "turns": {"min": 1, "max": 5, "step": 1, "initial": 5},
 "tokens": {"min": 500, "max": 5000, "step": 250, "initial": 2000},
 "stopNote": "The loop returns a labelled partial result."}
```

The widget counts **messages**, 10 in this run; each message to the model is one step, which its slider calls a *model turn*. Press **Run to the end**: at 2,000 tokens it stops before message 9, step 3, because the next call is over the budget. Raise the budget until the run finishes, then set the model turns allowed to 2.

## The code

```python
# script_id: day_048_first_agent/first_agent
# run: needs key · uv add openai
import json, os
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
ISSUES = {  # stand-in: 3 past Orbit issues typed in; R3 searches the real tracker
    4: {"title": "Monthly statement job runs twice, customers get two emails",
        "fix": "a lease longer than the job, ORBIT_LEASE=900"},
    113: {"title": "orbit doctor fails: heartbeat_seconds (120) <= "
                   "lease_seconds (300) / 3", "fix": "heartbeats 30 s"},
    176: {"title": "Long nightly export job runs twice: ORB-1101 "
                   "LeaseExpired then a second worker picks it up",
          "fix": "lease_seconds 900, heartbeat_seconds 30"}}
def tool(name, about, arg, kind):  # a strict function tool (Day 36)
    params = {"type": "object", "properties": {arg: {"type": kind}},
              "required": [arg], "additionalProperties": False}
    return {"type": "function", "name": name, "description": about,
            "strict": True, "parameters": params}
TOOLS = [tool("search_issues", "Id and title of each past Orbit issue whose "
              "title has any keyword.", "query", "string"),
         tool("get_issue", "Read one past issue: its title and fix.",
              "issue_id", "integer")]

def search_issues(query):
    words = query.lower().split()
    return {i: issue["title"] for i, issue in ISSUES.items()
            if any(w in issue["title"].lower() for w in words)}

RUN = {"search_issues": search_issues,
       "get_issue": lambda issue_id: ISSUES.get(issue_id, "no such issue")}

def run_agent(task: str, max_steps: int = 5, max_tokens: int = 20_000) -> str:
    client = OpenAI()
    items = [{"role": "user", "content": task}]  # sent in full on every call
    found = []  # what the tools returned, for a partial result
    used, last = 0, 0  # tokens: the run so far, and the last call
    for step in range(1, max_steps + 1):
        if used + last > max_tokens:  # guess: the next call costs at least the last
            return f"[partial: max_tokens] found so far: {found}"
        resp = client.responses.create(model=MODEL, input=items, tools=TOOLS)
        last = resp.usage.total_tokens
        used += last
        items += resp.output  # keep the model's function_call items (Day 35)
        calls = [c for c in resp.output if c.type == "function_call"]
        if not calls:
            return resp.output_text  # done: the model chose to answer
        for c in calls:
            out = RUN[c.name](**json.loads(c.arguments))
            found.append(out)
            print(f"step {step}: {c.name}({c.arguments}) -> {out}"
                  f"  [{used} tokens so far]")
            items.append({"type": "function_call_output",
                          "call_id": c.call_id, "output": json.dumps(out)})
    return f"[partial: max_steps] found so far: {found}"

task = ("Orbit issue #223: a 20-minute video job runs twice, ORB-1101 in "
        "the logs. Known issue? What fixed it?")
for budget in (2_000, 20_000):  # too small, then enough
    print(run_agent(task, max_tokens=budget), "\n")
```

```text
Output pending: filled from a recorded run.
```

What to look for: the 2,000-token run prints a step or two, then a `[partial: max_tokens]` line with what the tools found. The 20,000-token run answers with #176 and its fix.

Cost: under $0.01 on gpt-6-luna, both runs (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

One run proves little, so R3 (Days 61–62) scores the agent on five fixed Orbit issues. The realistic agent, with all five stops, error envelopes and tests, is in [the R3 folder](../../releases/r3/) (its stop check: `limit_hit()` in `atlas/graph.py`).

## Quick check

```toy quiz
{"questions": [
  {"q": "An agent's third model call costs far more tokens than its first, yet adds only a short tool result. Why?",
   "options": ["Each call re-sends the whole history", "The model switched to a bigger tier", "Tool results are billed at the output price"],
   "answer": 0, "why": "The loop sends every earlier item again, so each step costs more than the last."},
  {"q": "An agent loop checks a 60-second limit before each model call, yet one run took 3 minutes. Why?",
   "options": ["The step cap overrode the time limit", "One call ran long; the check runs only between calls", "The tools ran in parallel"],
   "answer": 1, "why": "A check between calls can't stop a call in flight; give each call its own timeout."},
  {"q": "A token budget stops an agent after it found the matching past issue, but before it answered. What should the loop return?",
   "options": ["Raise an error", "Retry with double the budget", "A labelled partial result with what the tools found"],
   "answer": 2, "why": "The findings are paid for and useful; the label tells the caller it isn't a full answer, and the caller decides what next."}
]}
```

## Next

Every call still re-sends the whole, growing history; [Day 49: Context Engineering](../Day_049_context_engineering/context_engineering.md) keeps it small and relevant.
