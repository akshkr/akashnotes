# The OpenAI Agents SDK

Each feature you add to the Day 48 loop is more loop code to own and debug. Atlas now needs follow-up questions on issue #223, a check that blocks pasted secrets and a pause before it posts a comment. OpenAI's Agents SDK ships all three, plus the loop itself, but it's pre-1.0, so its API can change under you.

## The big picture

```mermaid
flowchart TD
    APP["Atlas code: CLI, evals"] -->|"task"| AD["run_agent(): your adapter"]
    AD -->|"Agent + task"| R["Runner: the loop"]
    R -->|"Responses API"| M["Model"]
    M -->|"function_call"| T["Your tool: search_issues"]
    T -->|"result"| R
    R -->|"final_output, or MaxTurnsExceeded"| AD
    AD -->|"a plain string"| APP
    R -.->|"traces, on by default"| O["OpenAI Traces dashboard"]
```

The SDK (`uv add "openai-agents==0.24.0"`, imported as `agents`) runs the same loop you wrote on [Day 48](../Day_048_first_agent/first_agent.md). An **`Agent`** is configuration: a name, instructions, a model and tools. The **`Runner`** is the loop that calls the model and runs the tools. An **adapter** is the one function in your app that touches the SDK, so nothing else imports it.

> **Coming from Software Engineering?** It's the wrapper you'd put around any vendor client: your code calls your own interface, and only one module knows the vendor's types.

## How it works

### 1. One turn by hand

Give Atlas one tool, `search_issues`, which returns the title and fix of each matching past issue. Then trace #223, the 20-minute video job that runs twice with ORB-1101 in its logs:

```mermaid
sequenceDiagram
    participant A as Your code
    participant R as Runner
    participant M as Model
    participant T as search_issues
    A->>R: run_sync(atlas, "#223 ... known issue?")
    R->>M: turn 1: instructions + task + tool schema
    M-->>R: function_call search_issues("runs twice ORB-1101")
    R->>T: call your Python function
    T-->>R: issues 4 and 176, with their fixes
    R->>M: turn 2: everything + the tool result
    M-->>R: "Same cause as #176. Fix: lease_seconds 900"
    R-->>A: result.final_output
```

That's two **turns** (a turn is one model call). The `call_id` pairing, the growing item list and the "no function_call means done" check from Day 48 all still happen, inside the `Runner`.

### 2. `Agent` and `Runner` replace your loop

Each part of your Day 48 code has an SDK twin:

| Day 48 | The SDK |
|---|---|
| The `TOOLS` JSON schemas | `@function_tool`: the schema comes from type hints and the docstring, strict by default |
| The `for step in range(...)` loop | `Runner.run_sync(agent, task)`; `Runner.run` is the async version |
| `max_steps`, returning a partial | `max_turns`, default 10; going over raises `MaxTurnsExceeded` |
| `items` and `resp.output_text` | `result.new_items` and `result.final_output` |

> **Watch out:** Always pass `model=` to `Agent`. Without it, the SDK runs on its own default, `gpt-5.6-luna` in 0.24.0, not your `ATLAS_MODEL`, so your cost numbers are wrong.

### 3. Sessions, guardrails and approvals

These are the features you'd otherwise add to the loop yourself. Each is one argument:

| Built-in | What it does on #223 | How you turn it on |
|---|---|---|
| **Session** | A follow-up ("Which doc explains it?") sees the earlier turns | `session=SQLiteSession("issue-223", "chat.db")` on each run |
| **Input guardrail** | A check on the task that halts the run if it finds a pasted key | `Agent(input_guardrails=[...])`; it raises `InputGuardrailTripwireTriggered` |
| **Tool approval** | The run pauses before `post_comment`, so a person can say yes | `@function_tool(needs_approval=True)`; then `result.interruptions` |

To resume a paused run, approve or reject each item on `result.to_state()` and pass that state back to `Runner.run_sync`. Who should approve what is [Day 55](../Day_055_human_in_the_loop/human_in_the_loop.md)'s question.

### 4. Tracing is on by default

Unless you turn it off, every run uploads a trace to OpenAI's Traces dashboard, and its spans hold the issue text and the tool results. That's useful for debugging, but it's a data flow you didn't write.

| You want | Use |
|---|---|
| No traces, without changing code | the environment variable `OPENAI_AGENTS_DISABLE_TRACING=1` |
| No traces anywhere in the app | `set_tracing_disabled(True)`, once at startup |
| No trace for one run | `RunConfig(tracing_disabled=True)` |
| Traces without their content | `RunConfig(trace_include_sensitive_data=False)` |

Sending spans to your own tracer instead is [Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)'s job, and what data may leave at all is [Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)'s.

### 5. The adapter keeps the SDK in one file

```mermaid
flowchart TD
    CLI["cli.py"] -->|"run_agent()"| AD["adapter.py"]
    API["api.py"] -->|"run_agent()"| AD
    EV["evals.py"] -->|"run_agent()"| AD
    AD -->|"the only file that imports agents"| SDK["openai-agents==0.24.0, pinned"]
    UP["A release renames a field"] -.->|"you fix one file"| AD
```

`run_agent(task, max_steps)` keeps Day 48's `max_steps` stop and its string result, so its callers can't tell which loop is underneath. (Day 48's token budget isn't carried over here.) It also turns the SDK's exception into Day 48's labelled partial result. Pin the version exactly. To test without a key, pass the SDK's `ScriptedModel` (from `agents.testing`) as `model=`; it replays the tool calls and answers you script.

## When to use it

| | Your loop (Day 48) | The Agents SDK | LangGraph ([Day 53](../Day_053_langgraph_graphs/langgraph_graphs.md)) |
|---|---|---|---|
| You write | Every line of the loop | Tools and instructions | Nodes, edges and state |
| Built in | Nothing | Sessions, guardrails, approvals, tracing | Checkpoints, pauses, any routing you can draw |
| Best when | A small agent you must fully understand | An OpenAI agent that needs those built-ins soon | Custom steps, or runs that must survive a crash |
| You give up | Your time | Control of the loop, and a pre-1.0 API | A new mental model and more code |

OpenAI also documents a managed Agents API (beta) that runs the agent for you, but the released `openai` 3.46 has no client for it (⚠ verify against current docs).

## The code

```python
# script_id: day_056_openai_agents_sdk/sdk_agent
# run: needs key · uv add "openai-agents==0.24.0"
import json, os
from agents import Agent, MaxTurnsExceeded, RunConfig, Runner, function_tool

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
ISSUES = {  # stand-in: the same 3 past issues as Day 48
    4: {"title": "Monthly statement job runs twice, customers get two emails",
        "fix": "a lease longer than the job, ORBIT_LEASE=900"},
    113: {"title": "orbit doctor fails: heartbeat_seconds (120) <= "
                   "lease_seconds (300) / 3", "fix": "heartbeats 30 s"},
    176: {"title": "Long nightly export job runs twice: ORB-1101 "
                   "LeaseExpired then a second worker picks it up",
          "fix": "lease_seconds 900, heartbeat_seconds 30"}}

@function_tool  # the SDK builds the strict schema from the hints and docstring
def search_issues(query: str) -> str:
    """Title and fix of each past Orbit issue whose title has any keyword."""
    words = query.lower().split()
    hits = {i: issue for i, issue in ISSUES.items()
            if any(w in issue["title"].lower() for w in words)}
    return json.dumps(hits)

atlas = Agent(name="Atlas", model=MODEL, tools=[search_issues],
              instructions="Find the past Orbit issue that matches the new "
                           "one. Name its number and its fix.")

def run_agent(task: str, max_steps: int = 5) -> str:
    """The adapter: the one function in your app that touches the SDK."""
    config = RunConfig(tracing_disabled=True)  # on by default: sent to OpenAI
    try:
        result = Runner.run_sync(atlas, task, max_turns=max_steps,
                                 run_config=config)
    except MaxTurnsExceeded as e:  # the SDK raises; your app gets a partial
        items = e.run_data.new_items if e.run_data else []
        found = [i.output for i in items if i.type == "tool_call_output_item"]
        return f"[partial: max_steps] found so far: {found}"
    return str(result.final_output)

task = ("Orbit issue #223: a 20-minute video job runs twice, ORB-1101 in "
        "the logs. Known issue? What fixed it?")
for steps in (1, 5):  # too few, then enough
    print(run_agent(task, max_steps=steps), "\n")
```

```text
Output pending: filled from a recorded run.
```

What to look for: with one turn allowed, the run stops after the search and returns a `[partial: max_steps]` line holding issues 4 and 176. With five, the agent names #176 and its fix. There's no loop, schema or `call_id` in your code.

Cost: under $0.01 on gpt-6-luna, both runs (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A team runs the OpenAI Agents SDK with its default settings on customer support tickets. Where else does the ticket text go?",
   "options": ["Nowhere: the SDK only calls the model", "To OpenAI's Traces dashboard, because tracing is on by default", "Only to a local log file"],
   "answer": 1, "why": "Tracing is on unless you turn it off, and spans include prompts and tool outputs. Disable it, or drop the content with trace_include_sensitive_data=False."},
  {"q": "Thirty files in your app import a pre-1.0 agent SDK, and the next release renames a field on its run result. What would have kept the fix to one file?",
   "options": ["Never upgrading the SDK", "A thin adapter that alone imports the SDK and returns your own types", "Importing the SDK with a wildcard"],
   "answer": 1, "why": "If only one function touches the SDK, a breaking release changes that function and nothing else."},
  {"q": "An Agents SDK run uses up its max_turns while the model is still calling tools. What happens by default?",
   "options": ["It returns whatever text it has", "It keeps going until the model answers", "It raises MaxTurnsExceeded"],
   "answer": 2, "why": "The SDK raises rather than returning a partial result; an adapter can catch it and hand back what the tools found."}
]}
```

## Next

You now have the same agent twice, by hand and on the SDK; [Day 57: The Agent Framework Landscape](../Day_057_agent_frameworks/agent_frameworks.md) decides when each, or neither, is worth it.
