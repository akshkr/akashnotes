# The Agent Framework Landscape

Picking an agent framework off a job post can cost a team weeks to undo. Atlas's duplicate check on issue #223 needs one tool and two model calls, and the Day 48 loop already runs it. Every framework wraps that same loop, and differs in what it does for you and what it hides.

## The big picture

```mermaid
flowchart LR
    L["The loop: call the model, run its tools, repeat"]
    L -->|"+ nothing: every line is yours"| O["Your own loop (Day 48)"]
    L -->|"+ state, routing, checkpoints, pauses"| G["LangGraph (Day 53)"]
    L -->|"+ sessions, guardrails, approvals, tracing"| S["Agents SDK (Day 56)"]
    L -->|"+ typed output, injected deps, test models"| P["PydanticAI"]
    L -->|"+ indexes and query engines"| I["LlamaIndex"]
    L -->|"+ roles, tasks and crews"| C["CrewAI"]
```

A **framework** is a library that runs the loop for you. Each one automates a different slice of it, and each has **silent defaults**: choices it makes for you unless you override them. Choose by what it automates and what it hides. Often your own small loop is enough.

> **Coming from Software Engineering?** It's Flask versus Django again. The question is never which is best, only which batteries you need and which ones you're willing to have chosen for you.

## How to decide

### 1. Seven options, one table

Read across a row for what the framework does for you, and the trap that bites first. Versions and defaults were read from the installed packages on 2026-11-06.

| Option (pin) | It automates | Watch for |
|---|---|---|
| Your own loop (`openai==3.46.0`) | nothing: you write the schema, the loop and the stops | every feature is more loop code to own |
| LangGraph (`langgraph==1.2.20`) | state, routing, checkpoints, pauses and resume | on resume, `interrupt()` re-runs its node from the top |
| `create_agent` (`langchain==1.4.9`) | the standard model-and-tools graph, plus middleware for caps, retries and approvals | `ChatOpenAI()` with no model uses `gpt-3.5-turbo`, shut down 2026-10-23 |
| Agents SDK (`openai-agents==0.24.0`) | the loop, sessions, guardrails, approvals, handoffs, tracing | pre-1.0, so pin the exact version |
| PydanticAI (`pydantic-ai-slim[openai]==2.66.0`) | the loop, typed output that's validated, injected deps; `TestModel` runs tests with no key | with no key set, building an `"openai:..."` agent raises `UserError` |
| LlamaIndex (`llama-index-core==0.14.25`) | data first: indexes and query engines, with `FunctionAgent` on top | a hard-coded model table: `gpt-6.1-terra` raises `ValueError` |
| CrewAI (`crewai==1.15.36`) | role-based crews: `Agent(role, goal, backstory)`, `Task`, `Crew` | default `gpt-4.1-mini` over Chat Completions; pass `api="responses"` |

Under every row is the same loop: a model call and a list of tools, and it still needs a stop for a runaway run. You'll also meet A2A in job posts. It's a protocol, not a framework: an open spec under the Linux Foundation for one agent to call another, as MCP lets an agent call tools ([Day 39](../../Phase_4_Tools_and_MCP/Day_039_mcp_clients/mcp_clients.md)).

### 2. Lock-in and debuggability

The table says what a framework automates. These three questions say what it costs:

| Question | How to check | A good answer |
|---|---|---|
| **Lock-in**: what does leaving cost? | count the files that import it | one adapter file ([Day 56](../Day_056_openai_agents_sdk/openai_agents_sdk.md)) |
| **Debuggability**: can you see why it did that? | find each step's prompt, tool call and result | a trace or a printed step ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)) |
| **Testability**: does a test need a key? | look for a fake model | the SDK's `ScriptedModel`, PydanticAI's `TestModel` ([Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md)) |

PydanticAI also does **dependency injection**: each run hands the tools their database or tracker, so a test can pass a fixture instead of a global.

> **Watch out:** Four defaults act without a line of your code. Set each one on purpose:
> - **Tracing:** the Agents SDK uploads every run, prompts and tool results included, to OpenAI's Traces dashboard.
> - **Retries:** the OpenAI client under your own loop and the SDK retries a failed call twice, and PydanticAI re-asks the model once when its output fails validation.
> - **The model:** without `model=`, the SDK runs on `gpt-5.6-luna`, not your `ATLAS_MODEL`.
> - **The recursion limit:** LangGraph 1.2 allows 10,007 node runs before it stops a looping graph.

### 3. Pick for Atlas

```mermaid
flowchart TD
    Q1{"Can you write the steps down?"} -->|"yes"| W["A workflow, no agent (Day 41)"]
    Q1 -->|"no"| Q2{"Need a custom step, like verify, or to survive a crash?"}
    Q2 -->|"yes"| G["LangGraph (Days 53, 54)"]
    Q2 -->|"no"| Q3{"Need sessions, guardrails or approvals now?"}
    Q3 -->|"yes"| S["Agents SDK, behind an adapter"]
    Q3 -->|"no"| O["Your own loop (Day 48)"]
```

In all three Atlas jobs the model picks the next step, like what to search for, so none is a workflow:

| Atlas job | Custom step or a crash? | Built-ins now? | Pick |
|---|---|---|---|
| Duplicate check on #223: one read-only tool | no | no | your own loop |
| Follow-ups on #223, blocking pasted keys | no | yes | the Agents SDK |
| R3's investigator: a `verify` step, a pause before it posts | yes | (not asked) | LangGraph |

If the answer must be a typed object with offline tests, PydanticAI fits the same branch as your own loop. Adopt a framework when you'd otherwise build the same feature twice.

## The code

The measurement behind picking your own loop for #223: the same three duplicate checks through both loops.

```python
# script_id: day_057_agent_frameworks/compare_loops
# run: needs key · uv add openai "openai-agents==0.24.0"
import inspect, json, os
from agents import Agent, RunConfig, Runner, function_tool
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
PAST = {  # stand-in: 4 past Orbit issues typed in; R3 searches the tracker
    4: "Monthly statement job runs twice, customers get two emails",
    59: "Nightly job ran twice on the DST change in Europe (ORB-1402)",
    143: "Reconnect storm after Redis failover, ORB-1001 flood",
    176: "Long nightly export job runs twice: ORB-1101 LeaseExpired"}
CASES = {  # a new issue, and the past issue it duplicates
    "#223: 20-minute video job runs twice on two workers (ORB-1101)": 176,
    "#240: 01:30 job ran twice on the US DST fall back (ORB-1402)": 59,
    "#161: Redis failover causes a reconnect storm (ORB-1001)": 143}
ASK = "Which past Orbit issue does this duplicate? Give its number. "

def search_issues(query: str) -> str:
    """Id and title of each past Orbit issue whose title has any keyword."""
    words = query.lower().split()
    return json.dumps({i: title for i, title in PAST.items()
                       if any(w in title.lower() for w in words)})

def hand_loop(task, max_steps=5):  # Day 48's loop, minus the token budget
    params = {"type": "object", "properties": {"query": {"type": "string"}},
              "required": ["query"], "additionalProperties": False}
    tool = {"type": "function", "name": "search_issues", "strict": True,
            "description": search_issues.__doc__, "parameters": params}
    items = [{"role": "user", "content": task}]
    tokens = 0
    for step in range(1, max_steps + 1):
        resp = client.responses.create(model=MODEL, input=items, tools=[tool])
        tokens += resp.usage.total_tokens
        items += resp.output
        calls = [c for c in resp.output if c.type == "function_call"]
        if not calls:
            return resp.output_text, step, tokens
        for c in calls:  # answer each call under its call_id
            out = search_issues(**json.loads(c.arguments))
            items.append({"type": "function_call_output",
                          "call_id": c.call_id, "output": out})
    raise RuntimeError("out of steps")  # the SDK raises MaxTurnsExceeded

def sdk_agent(task, max_steps=5):  # Day 56's adapter, minus its partial result
    atlas = Agent(name="Atlas", model=MODEL,
                  tools=[function_tool(search_issues)])
    run = Runner.run_sync(atlas, task, max_turns=max_steps,  # tracing: on
                          run_config=RunConfig(tracing_disabled=True))
    usage = run.context_wrapper.usage
    return str(run.final_output), usage.requests, usage.total_tokens

client = OpenAI()
for agent in (hand_loop, sdk_agent):
    total = {"pass": 0, "steps": 0, "tokens": 0}
    for issue, gold in CASES.items():
        answer, steps, tokens = agent(ASK + issue)
        total["pass"] += str(gold) in answer
        total["steps"] += steps
        total["tokens"] += tokens
    lines = len(inspect.getsource(agent).splitlines())
    print(f"{agent.__name__:9}  {total}  lines of code: {lines}")
```

```text
Output pending: filled from a recorded run.
```

What to look for: both loops should pass 3 of 3 in about 2 steps per case, at nearly the same token count (illustrative until the run is recorded). The line counts don't depend on the model: 19 for `hand_loop`, 7 for `sdk_agent`. The SDK writes the schema, the loop and the `call_id` pairing for you: 12 lines here. That's too little to pay for a pre-1.0 dependency, so for this job your own loop stays.

Cost: under $0.01 on gpt-6-luna, all six runs (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An agent must pause for a person's approval before it posts a comment, and the wait can outlast a server restart. What's the sound choice?",
   "options": ["Your own small loop, with the paused run kept in memory", "LangGraph with a checkpointer, resumed by thread_id after the restart", "A CrewAI crew with a reviewer role"],
   "answer": 1, "why": "A run that must survive a restart needs its state saved after every step. LangGraph's checkpointer does that, and interrupt() resumes at the paused step."},
  {"q": "An agent needs one read-only tool, finishes in two model calls, and never pauses or persists. What's the sound first choice?",
   "options": ["Your own small loop", "A LangGraph graph with a Postgres checkpointer", "A CrewAI crew with three roles"],
   "answer": 0, "why": "Nothing here needs what a framework automates, and every line of your own loop is visible when it misbehaves."},
  {"q": "You want unit tests for a PydanticAI agent that run in CI with no API key. What do you reach for?",
   "options": ["A cheaper model ID", "Its TestModel, swapped in for the real model", "Recording one live run and replaying it by hand"],
   "answer": 1, "why": "TestModel ships with PydanticAI: it calls your tools and returns schema-valid output without touching the network."}
]}
```

## Next

Whichever loop you pick, one day a run will go wrong without an error to show for it; [Day 58: Debugging Agents](../Day_058_debugging_agents/debugging_agents.md) reads the trace to find out why.
