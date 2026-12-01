# LangGraph I: Graphs, State & Routing

Adding one check to the Day 48 agent means editing the middle of its loop. Its state lives in local variables and its routing in `if`s, so nothing outside the loop can see a step, pause between two or slot in a new one. R3's investigator needs all three. On issue #223, for example, a new step checks every citation before the answer goes out.

## The big picture

```mermaid
flowchart TD
    S(["START"]) --> A["agent: call the model"]
    A -->|"tool calls, under 5 steps"| T["tools: run each call"]
    T -->|"always"| A
    A -->|"answered, or 5 steps used"| E(["END"])
    ST[("state: messages, steps")]
    A -.-|"reads and updates"| ST
    T -.-|"reads and updates"| ST
```

LangGraph runs your agent as a **graph**. Each **node** is a plain function that reads the shared **state**, a typed dict, and returns only the fields it changed. **Edges** say which node runs next. The loop is still there, but now it's two named nodes and one visible decision.

> **Coming from Software Engineering?** It's a state machine you declare instead of burying in a loop: the edges are its transition table, and `compile()` checks that table once, before any run.

## How it works

### 1. Your loop is already a state machine

```mermaid
stateDiagram-v2
    state "client.responses.create(...)" as M
    state "for c in calls: run it" as T
    [*] --> M: items = [task]
    M --> T: the reply has function_call items
    T --> M: outputs appended to items
    M --> [*]: the model answers (no function_call)
    T --> [*]: a limit hit before the next call
    note right of M: the state is locals like items, step and used
```

This is the [Day 48 loop](../Day_048_first_agent/first_agent.md) drawn as states. It has two states, five transitions and some data, but they hide inside one function. LangGraph gives each a name: the two states become the `agent` and `tools` nodes, the locals become the state, and the `if`s become edges.

### 2. Nodes return updates, reducers merge them

A node never edits the state. It returns a small dict, and LangGraph merges it in. Here's a run on #223, one row per node:

| After | The node returned | `messages` | `steps` |
|---|---|---|---|
| input | the task | 1 message | 0 |
| `agent` | its reply, asking for `search_issues` | 2 | 1 |
| `tools` | the search result | 3 | 1 |
| `agent` | its reply, the answer | 4 | 2 |

A **reducer** is the rule for merging one field: `add_messages` appends each new message, and a field with no reducer, like `steps`, is replaced by the value returned. The state is declared as a `TypedDict` with `Annotated` fields; the [Python primer](../../Appendix_Primers/A03_python_for_this_course.md) covers both.

### 3. Conditional edges route the run

```mermaid
flowchart TD
    A["agent returns its reply"] --> Q{"after_agent(state)"}
    Q -->|"tool calls, steps under 5"| T["go to tools"]
    Q -->|"no tool calls"| E["END: the answer"]
    Q -->|"5 steps used"| P["END: out of steps"]
```

A **conditional edge** is a function that reads the state and returns the next node's name. On #223 it returns `"tools"` after step 1 and `END` after step 2. Day 48's other limits (tokens, time and errors) become more checks in this one function; R3's version is `limit_hit()`. A node can also route itself by returning `Command(goto=..., update=...)`, but R3 keeps every route in an edge, where you can see it.

> **Watch out:** LangGraph has its own fuse, `recursion_limit`, but in version 1.2 it defaults to 10,007 node runs. A router with no step check can loop for a long time on your bill, so count steps in the state and pass `{"recursion_limit": 25}` on every run.

### 4. `create_agent` builds the standard graph for you

Most agents are this exact graph, so LangChain ships it:

```python
# script_id: day_053_langgraph_graphs/standard_agent
# fragment
from langchain.agents import create_agent  # uv add langchain
from langchain.agents.middleware import ModelCallLimitMiddleware

graph = create_agent(ChatOpenAI(model=MODEL, use_responses_api=True),
                     tools=[search_issues],
                     middleware=[ModelCallLimitMiddleware(run_limit=5)])
final = graph.invoke({"messages": [("user", task)]})
```

It returns a compiled graph built on two nodes, `model` and `tools`. Day 48's step cap becomes middleware, which hooks in around the model node. Build your own `StateGraph` when you need a node it doesn't have, like R3's `verify`, which checks citations and sends the model back to fix them.

## When to use it

| Your agent | Use |
|---|---|
| One loop, nothing to pause, few limits | your own loop ([Day 48](../Day_048_first_agent/first_agent.md)) |
| The standard model-and-tools loop, plus caps or retries | `create_agent` |
| Its own nodes, routes or pause points | a `StateGraph` |

For fixed steps with no loop, a [Day 41 workflow](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md) is simpler than any graph.

## The code

The two-node graph from the big picture, run on #223:

```python
# script_id: day_053_langgraph_graphs/two_node_graph
# run: needs key · uv add langgraph langchain-openai
import json, os
from typing import Annotated, TypedDict
from langchain_core.messages import AnyMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
MAX_STEPS = 5  # model calls, as on Day 48
ISSUES = {  # stand-in: 2 past issues typed in; R3 searches the real tracker
    4: "Monthly statement job runs twice. Fix: ORBIT_LEASE=900",
    176: "Long nightly export job runs twice: ORB-1101 LeaseExpired. "
         "Fix: lease_seconds 900, heartbeat_seconds 30"}

@tool  # LangChain reads the schema from the hints and docstring
def search_issues(query: str) -> dict:
    """Past Orbit issues (title and fix) that contain any keyword."""
    words = query.lower().split()
    return {i: text for i, text in ISSUES.items()
            if any(w in text.lower() for w in words)}

llm = ChatOpenAI(model=MODEL, use_responses_api=True)
llm = llm.bind_tools([search_issues])  # send its schema on every call

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]  # reducer: append
    steps: int  # no reducer: a returned value replaces the old one

def agent(state: AgentState) -> dict:  # node 1: one model call
    reply = llm.invoke(state["messages"])
    return {"messages": [reply], "steps": state["steps"] + 1}

def tools(state: AgentState) -> dict:  # node 2: answer every tool call
    replies = []
    for call in state["messages"][-1].tool_calls:
        found = search_issues.invoke(call["args"])
        replies.append(ToolMessage(json.dumps(found), tool_call_id=call["id"]))
    return {"messages": replies}

def after_agent(state: AgentState) -> str:  # the conditional edge
    if state["messages"][-1].tool_calls and state["steps"] < MAX_STEPS:
        return "tools"
    return END  # the model answered, or the steps ran out

g = StateGraph(AgentState)
g.add_node("agent", agent)
g.add_node("tools", tools)
g.add_edge(START, "agent")
g.add_conditional_edges("agent", after_agent, ["tools", END])
g.add_edge("tools", "agent")
graph = g.compile()

task = "Orbit #223: a 20-min video job runs twice, ORB-1101. Known issue?"
final = graph.invoke({"messages": [("user", task)], "steps": 0},
                     {"recursion_limit": 25})  # LangGraph's own fuse
print([m.type for m in final["messages"]])  # the path the run took
print(final["messages"][-1].text)
```

```text
Output pending: filled from a recorded run.
```

What to look for: the path `['human', 'ai', 'tool', 'ai']` is the task, then agent, tools, agent and END, each node's reply appended by the reducer. The answer names #176 and its fix.

Cost: under $0.01 on gpt-6-luna (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

The full investigator graph, with its `verify` node and all of Day 48's limits, is `build_investigator_graph()` in [the R3 folder](../../releases/r3/).

## Quick check

```toy quiz
{"questions": [
  {"q": "A LangGraph agent's state declares `messages: list` with no reducer. After its first tool call, the model seems to forget the task it was given. Why?",
   "options": ["Each node's returned list replaces the whole history", "The graph was compiled without a checkpointer", "The conditional edge skipped the agent node"],
   "answer": 0, "why": "With no reducer, a returned value replaces the old one. Annotate `messages` with `add_messages` so each update is appended."},
  {"q": "A LangGraph router sends the run to the tools node whenever the reply has tool calls. The model keeps calling a tool that always fails. Which fix belongs in the graph?",
   "options": ["Lower the model's temperature", "Count model calls in the state and route to END at a cap", "Rely on LangGraph's default recursion limit"],
   "answer": 1, "why": "Your router decides when the run ends. The default recursion_limit is 10,007 node runs in LangGraph 1.2, far too many to protect your bill."},
  {"q": "Which agent needs a hand-built LangGraph StateGraph rather than LangChain's `create_agent`?",
   "options": ["A model-and-tools loop with a cap of 5 model calls", "A model-and-tools loop with a system prompt", "One that checks citations in its own node and sends the model back when they fail"],
   "answer": 2, "why": "`create_agent` builds the standard model-and-tools graph, with caps as middleware. A node and route of your own need your own graph."}
]}
```

## Next

This graph lives in memory, so a restart halfway through loses every step; [Day 54: LangGraph II: Durable Execution, Checkpoints & Time Travel](../Day_054_langgraph_durability/langgraph_durability.md) saves the state after each node.
