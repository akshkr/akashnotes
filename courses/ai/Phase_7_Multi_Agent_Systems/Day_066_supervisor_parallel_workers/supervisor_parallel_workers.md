# Supervisor & Parallel Workers with LangGraph

Running every search on every Orbit issue wastes model calls when one search would do. Issue #239 asks whether an SQS queue's visibility timeout must match `lease_seconds`, and the docs answer that alone. Issue #161, a Redis reconnect storm on 3.1.0, needs the docs, the changelog and past issues.

## The big picture

```mermaid
flowchart TD
    I["Issue #161"] --> S["Supervisor: a model picks the workers"]
    S -->|"docs task"| D["docs worker"]
    S -->|"releases task"| R["releases worker"]
    S -->|"issues task"| P["issues worker"]
    D -->|finding| J["Join: merge the findings"]
    R -->|finding| J
    P -->|finding| J
    J --> A["Answer, complete or partial"]
```

A **supervisor** is a model call that reads the issue and decides which workers to run. Each **worker** gets only its own task, runs at the same time as the others, and returns a finding. The **join** waits for every worker, then merges what they found. In [Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md) your code fixed the fan-out, the set of jobs started at once. Here a model picks it, so #239 gets one worker and #161 gets three.

> **Coming from Software Engineering?** It's scatter-gather, like `Promise.all`, except a model writes the list of jobs at runtime.

## How it works

### 1. Trace the state by hand

LangGraph runs a graph in **supersteps**: every node that's ready runs in the same tick, and their writes merge at the end of it. Here is #161:

| Superstep | What ran | State after it |
|---|---|---|
| 1 | `supervisor` | `tasks`: docs, releases, issues |
| 2 | 3 × `worker`, at once | `findings`: one line from each worker |
| 3 | `join` | `answer`: a 3.1.0 bug, fixed in 3.1.2 (see #143) |

On #239 the same graph runs one worker in superstep 2. In superstep 2 of #161, three workers write `findings` in the same tick, so the state needs a rule to merge them.

### 2. The supervisor, `Send` and the join

The supervisor returns a plan as a structured output ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)). For #161:

```json
{"tasks": [
  {"worker": "docs", "question": "What does an ORB-1001 flood after a failover mean?"},
  {"worker": "releases", "question": "Is the 3.1.0 reconnect storm fixed in a later release?"},
  {"worker": "issues", "question": "Has this storm been reported before?"}
]}
```

`worker` is a `Literal` of three names, which becomes an enum in the schema, so the model can't invent a fourth. A conditional edge turns each task into `Send("worker", {...})`, which schedules one run of the `worker` node with that input. Three `Send`s mean three runs at once.

```mermaid
sequenceDiagram
    participant S as supervisor
    participant W as 3 worker runs
    participant J as join
    S->>W: Send x3, one task each
    par at the same time
        W-->>W: docs worker
    and
        W-->>W: releases worker
    and
        W-->>W: issues worker
    end
    W->>J: 3 findings, appended by the reducer
    Note over J: runs once, after the last worker
```

The join has two parts. A reducer on `findings` ([Day 53](../../Phase_6_Agents/Day_053_langgraph_graphs/langgraph_graphs.md)), here `operator.add`, appends the three writes instead of rejecting them. The edge `worker → join` then runs the join once, after every branch is done.

### 3. Shared and private state

| State | Kind | Who reads it |
|---|---|---|
| `issue` | shared | the supervisor |
| `tasks` | shared | the fan-out edge |
| `findings` (reducer: append) | shared | the join |
| `answer` | shared | your app |
| `{"issue", "task"}`, one per `Send` | private | that one worker |

A worker never sees the graph's state, only the input its `Send` carried. That is [Day 64](../Day_064_multi_agent_when/multi_agent_when.md)'s context isolation, enforced by the input: the docs worker never reads the issues worker's search results. The rule of thumb: if only one worker needs a value, it travels in that worker's `Send`, not the shared state.

### 4. Budgets and partial results

A model picks the fan-out, so your code bounds it:

| Budget | Where it's checked | When it's hit |
|---|---|---|
| At most 3 workers | the fan-out edge | extra tasks are dropped |
| 2 seconds per worker | inside the worker | it returns a `FAILED` finding |
| Steps and tokens per worker | the worker's own loop ([Day 48](../../Phase_6_Agents/Day_048_first_agent/first_agent.md)) | it returns what it found so far |

The workers run at once, so #161 waits for its slowest worker, not the sum. If the issues worker hangs, the 2-second budget cuts it off, and the other two findings still answer the issue:

```text
[partial] docs: ... 3.1.0 bug | releases: ... 3.1.2 fixes the reconnect storm | issues: FAILED (over 2.0 s)
```

> **Watch out:** If one worker raises, the whole superstep fails: `invoke` raises, and the findings the other workers paid for are lost. Catch the error inside the worker and return a labelled failure.

With a checkpointer ([Day 54](../../Phase_6_Agents/Day_054_langgraph_durability/langgraph_durability.md)), a resume after such a crash reruns only the workers that didn't finish; the finished workers' writes are kept.

## The code

```python
# script_id: day_066_supervisor_parallel_workers/supervisor_fanout
# run: needs key · uv add langgraph openai pydantic
import asyncio, operator, os
from typing import Annotated, Literal, TypedDict
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from openai import AsyncOpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
MAX_WORKERS = 3  # budget: the model can't fan out wider than this
WORKER_SECONDS = 2.0  # budget: each worker's time limit
SECONDS = {"docs": 0.5, "releases": 0.5, "issues": 9.0}  # issues hangs today
ISSUES = {  # stand-in: two issues, and what each worker would find
    "#239 SQS: must the visibility timeout match lease_seconds? Orbit 3.2.1": {
        "docs": "broker-sqs: Orbit sets the visibility timeout itself"},
    "#161 Redis failover: reconnect storm, ORB-1001 flood. Orbit 3.1.0": {
        "docs": "error-codes: ORB-1001 floods after failover: 3.1.0 bug",
        "releases": "changelog: 3.1.2 fixes the reconnect storm",
        "issues": "#143: the same storm on 3.1.0"}}

class Task(BaseModel):
    worker: Literal["docs", "issues", "releases"]  # an enum: no new names
    question: str
class Plan(BaseModel):  # the supervisor's structured output
    tasks: list[Task]

class State(TypedDict):  # shared: the supervisor and the join read it
    issue: str
    tasks: list[Task]
    findings: Annotated[list[str], operator.add]  # reducer: append
    answer: str

async def supervisor(state: State) -> dict:  # a model picks the workers
    resp = await AsyncOpenAI().responses.parse(
        model=MODEL, input=state["issue"], text_format=Plan,
        instructions="Pick only the workers this Orbit issue needs: docs "
                     "(manuals), issues (past reports), releases (changelog).")
    return {"tasks": resp.output_parsed.tasks}

def fan_out(state: State) -> list[Send]:  # one Send per task, all at once
    return [Send("worker", {"issue": state["issue"], "task": task})
            for task in state["tasks"][:MAX_WORKERS]]

async def worker(private: dict) -> dict:  # private: only its own task
    name = private["task"].worker
    try:  # stand-in for a Day 48 tool loop, under a time budget
        await asyncio.wait_for(asyncio.sleep(SECONDS[name]), WORKER_SECONDS)
        found = ISSUES[private["issue"]].get(name, "nothing")
    except TimeoutError:  # over budget: report it, don't crash the run
        found = f"FAILED (over {WORKER_SECONDS} s)"
    return {"findings": [f"{name}: {found}"]}

def join(state: State) -> dict:  # runs once, after every worker is done
    failed = any("FAILED" in f for f in state["findings"])
    label = "partial" if failed else "complete"
    return {"answer": f"[{label}] " + " | ".join(state["findings"])}

g = StateGraph(State)
g.add_node("supervisor", supervisor)
g.add_node("worker", worker)
g.add_node("join", join)
g.add_edge(START, "supervisor")
g.add_conditional_edges("supervisor", fan_out, ["worker"])
g.add_edge("worker", "join")
g.add_edge("join", END)
graph = g.compile()

for issue in ISSUES:
    out = asyncio.run(graph.ainvoke({"issue": issue}))
    print(out["answer"])
```

```text
Output pending: filled from a recorded run.
```

What to look for: #239 runs only the docs worker and comes back `[complete]`. #161 runs all three at once, stops at the 2-second budget instead of waiting 9 seconds for the hung worker, and comes back `[partial]` with the issues worker marked `FAILED`. On a set of Orbit issues, the supervisor runs about 2 workers per issue instead of Day 41's fixed 3 (illustrative). The price is one extra model call per issue.

Cost: under $0.01 on gpt-6-luna for both supervisor calls (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "Three parallel LangGraph workers each return an update to the same state field, and the run fails with InvalidUpdateError. What's missing?",
   "options": ["A reducer on that field, so the writes are merged", "A higher recursion_limit", "async on the worker nodes"],
   "answer": 0, "why": "Without a reducer a field takes one value per superstep; a reducer such as operator.add appends each worker's write."},
  {"q": "A supervisor sends three workers in parallel. Two finish, one raises an exception, and the caller gets nothing back. What's the fix?",
   "options": ["Run the workers one at a time", "Catch the error inside the worker and return a labelled failed finding", "Give the supervisor a longer prompt"],
   "answer": 1, "why": "An exception fails the whole superstep and loses the others' findings; a labelled failure lets the join return a partial result."},
  {"q": "Every incoming issue needs the same three checks, every time. A model supervisor, or a fan-out fixed in code?",
   "options": ["A model supervisor, so it can adapt", "A fan-out fixed in code", "Either costs the same"],
   "answer": 1, "why": "A supervisor pays off only when the right workers differ by input; when they never do, it's an extra model call that can also choose wrong."}
]}
```

## Next

Each worker returns one finding and the join only lists them, so nothing settles what happens when two workers disagree; [Day 67: Debate, Consensus & Multi-Agent Operations](../Day_067_debate_multi_agent_ops/debate_multi_agent_ops.md) takes that on.
