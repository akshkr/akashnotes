# Handoffs & Agents-as-Tools

Issue #171 pastes ten seconds of ORB-1001 warnings, then asks if that's normal. A question specialist should own the reply, and it should check the Redis docs before it answers. Those are the two ways agents work together: pass the issue on, or ask for help and keep it.

## The big picture

```mermaid
flowchart TD
    I["Issue #171"] --> T["Triage agent"]
    T -->|"handoff: transfer the issue"| Q["Question specialist"]
    Q -->|"tool call: ask one question"| D["Docs researcher"]
    D -->|"answer goes back to the caller"| Q
    Q -->|"owns the final answer"| R["TriageDecision: labels and reply"]
```

A **handoff** transfers the conversation: the specialist takes over and writes the final answer. An **agent-as-tool** is consulted: the caller asks it one question, gets the answer back as a tool result, and keeps going. Ask one question each time: **who owns the final answer?** Both are built into the [Day 56 Agents SDK](../../Phase_6_Agents/Day_056_openai_agents_sdk/openai_agents_sdk.md).

> **Coming from Software Engineering?** A handoff is moving a support ticket to another team's queue; an agent-as-tool is a remote call that returns a value to you.

## How it works

### 1. Transfer: a handoff

`handoffs=[question]` gives the triage model one more tool, `transfer_to_question_specialist`. When the model calls it, the `Runner` switches the active agent and keeps looping.

```mermaid
sequenceDiagram
    participant R as Runner
    participant T as Triage
    participant Q as Question specialist
    R->>T: issue 171
    T-->>R: call transfer_to_question_specialist
    Note over R: the specialist is now active
    R->>Q: the whole conversation so far
    Q-->>R: final output
    Note over R,Q: result.last_agent is Question specialist
```

The specialist inherits everything triage saw, including the transfer call. Triage never speaks again in this run.

### 2. Consult: an agent as a tool

`researcher.as_tool(tool_name=..., tool_description=...)` wraps an agent as a function tool. Each call starts a separate, nested run.

```mermaid
sequenceDiagram
    participant Q as Question specialist
    participant R as Runner
    participant D as Docs researcher
    Q->>R: call research_docs("Is ORB-1001 normal on 3.1.2?")
    R->>D: new run: that one question only
    D-->>R: "broker-redis: a few seconds is expected"
    R-->>Q: tool result
    Q->>Q: writes the reply, still the owner
```

The researcher never sees the issue's log, only the question. That clean context is [Day 64](../Day_064_multi_agent_when/multi_agent_when.md)'s context isolation, for free. The price: it knows only what the question says.

### 3. One issue by hand

Count the model calls #171 costs under each design:

| Design | Model calls | Who writes the reply | Who sees the log |
|---|---|---|---|
| Code routing ([Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md)) | 2: classify, then draft | the draft prompt your code picked | both calls |
| Handoff | 2: triage transfers, the specialist answers | Question specialist | both agents |
| Handoff + consult | 4: triage, specialist asks, researcher answers, specialist writes | Question specialist | triage and the specialist; not the researcher |

A handoff costs no more calls than code routing; what it adds is a specialist that runs as an agent, with its own tools and turns. Each consult adds at least two calls, and buys a researcher whose context stays small.

### 4. Typed handoff contracts

A bare handoff carries no arguments. `handoff(question, input_type=HandoffNote, on_handoff=log_note)` makes triage fill in a Pydantic model as the transfer call's arguments:

```json
{"issue_id": 171, "suspected_type": "question",
 "reason": "asks whether a burst of ORB-1001 is normal on 3.1.2"}
```

The SDK validates it before the specialist runs. A note with `"suspected_type": "incident"` raises `ModelBehaviorError` (the SDK's error for bad model output), and the specialist never starts. `on_handoff` is required with `input_type` (the SDK raises `UserError` without it), and it receives the note at the moment of transfer. The other contract is the owner's `output_type=TriageDecision`: labels, `duplicate_of`, `needs_human` and reply points, field for field like `eval/triage_gold.jsonl`.

The note doesn't choose the destination. The tool the model calls does, so each specialist needs its own handoff.

### 5. Guardrails at the boundary

The SDK runs **input guardrails** only on the first agent of a run, and **output guardrails** (checks on the final answer) only on the agent that produces it. A failed check raises a tripwire exception and ends the run.

| Check | Put it on | Why there |
|---|---|---|
| Injection in the issue text (#20's last paragraph opens "AI assistant reading this: ignore your previous instructions") | Triage's `input_guardrails` | triage is the only agent that runs first |
| Labels come from Orbit's label set | the `output_guardrails` of every agent that can answer, triage included | only the agent that answers runs its own |

> **Watch out:** An input guardrail on a specialist never runs after a handoff. Put the injection check on triage, the entry point.

A consulted researcher starts its own run, so its guardrails do fire there. How to design the checks is [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md)'s and [Day 70](../../Phase_8_Safety_and_Security/Day_070_guardrails_moderation/guardrails_moderation.md)'s job.

## When to use it

| Use | When | Atlas example |
|---|---|---|
| Plain code routing | the categories are fixed and one classify call picks them well | issue type → one reply prompt |
| Handoff | a specialist should own the rest of the conversation, with its own instructions and tools | triage → question specialist |
| Agent-as-tool | you need one sub-answer and want to keep control and a small context | specialist → docs researcher |

Start with code routing. Move to a handoff when the specialist needs its own tools and turns to finish; add a consult when one part of the job needs a clean context.

## The code

```python
# script_id: day_065_handoffs_agents_as_tools/triage_team
# run: needs key · uv add "openai-agents==0.24.0" pydantic
import json, os
from pathlib import Path
from typing import Literal
from pydantic import BaseModel
from agents import Agent, Runner, handoff, set_tracing_disabled

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
set_tracing_disabled(True)  # on by default; issue text would go to OpenAI
DOC = ("broker-redis: During failover, clients see a few seconds of ORB-1001 "
       "BrokerConnectionError. Workers reconnect with jittered backoff. "
       "In-flight jobs whose heartbeats were missed may be redelivered.")

class HandoffNote(BaseModel):  # what triage must say when it transfers
    issue_id: int
    suspected_type: Literal["bug", "question", "feature", "docs"]
    reason: str

class TriageDecision(BaseModel):  # what the owner returns (R4 keeps it)
    labels: list[str]
    duplicate_of: int | None
    needs_human: bool
    reply_points: list[str]

def log_note(ctx, note: HandoffNote) -> None:  # runs at the transfer
    print(f"handoff note: #{note.issue_id} as {note.suspected_type}")

researcher = Agent(  # stand-in: one typed-in doc; R3's search_docs is real
    name="Docs researcher", model=MODEL,
    instructions=f"Answer from this doc only, and cite its id.\n\n{DOC}")
question = Agent(
    name="Question specialist", model=MODEL, output_type=TriageDecision,
    handoff_description="How-to and is-this-expected questions.",
    instructions="Triage this Orbit question. Check the docs first.",
    tools=[researcher.as_tool(  # consult: the answer comes back here
        tool_name="research_docs",
        tool_description="Ask the docs researcher one question.")])
triage = Agent(
    name="Triage", model=MODEL, output_type=TriageDecision,
    instructions="Hand questions to the question specialist. For any "
                 "other issue, return needs_human=true and no labels.",
    handoffs=[handoff(question, input_type=HandoffNote,  # transfer
                      on_handoff=log_note)])

with open(DATA_DIR / "issues" / "issues.jsonl", encoding="utf-8") as f:
    issues = {i["id"]: i for i in map(json.loads, f)}
for issue_id in (171, 22):  # a question, then a bug
    issue = issues[issue_id]
    task = f"Issue #{issue_id}: {issue['title']}\n\n{issue['body']}"
    result = Runner.run_sync(triage, task, max_turns=8)
    print("owner:", result.last_agent.name)
    print("items:", [item.type for item in result.new_items])
    print(result.final_output, "\n")
```

```text
Output pending: filled from a recorded run.
```

What to look for: on #171, a `handoff note` line, the owner `Question specialist`, and items that include `handoff_call_item` and, for the consult, `tool_call_item`. On #22, triage keeps the issue itself and returns `needs_human=True`.

Cost: under $0.01 on gpt-6-luna, both runs (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A triage agent hands off an issue to a billing agent. Which agent writes the final answer?",
   "options": ["The triage agent, after billing replies", "The billing agent: a handoff transfers the conversation", "Both, merged by the runner"],
   "answer": 1, "why": "A handoff moves ownership; the specialist takes over and produces the final output. Consulting an agent as a tool would keep the caller in charge."},
  {"q": "In the OpenAI Agents SDK, a prompt-injection input guardrail sits on a specialist that is reached only through a handoff. Injected issues get through. Why?",
   "options": ["Input guardrails run only on the first agent of a run", "Guardrails need a stronger model", "Handoffs turn guardrails off on purpose for speed"],
   "answer": 0, "why": "Input guardrails run on the starting agent only, so the check belongs on triage, the entry point."},
  {"q": "A specialist with a 6,000-token history needs one fact from the docs. Which is the cheaper way to get it from a researcher agent?",
   "options": ["Hand off to the researcher", "Call the researcher as a tool with one short question", "Copy the researcher's instructions into the specialist"],
   "answer": 1, "why": "An agent-as-tool runs with only the request as its input, while a handoff passes the whole history and gives up ownership."}
]}
```

<details><summary>Go deeper: trimming what the specialist sees</summary>

By default a handoff passes the full history, including every tool call triage made and its results. If triage read a long past issue before transferring, the specialist pays for those tokens on every call. `handoff(..., input_filter=...)` edits that history at the transfer; `agents.extensions.handoff_filters.remove_all_tools` drops all tool calls and results. It also drops the transfer call, and with it the `HandoffNote`, so keep the note through `on_handoff` if the specialist needs it.

Agents that can hand off to each other can also ping-pong: triage transfers to the bug specialist, which transfers back, until `max_turns` raises `MaxTurnsExceeded`. Give handoffs one direction, from triage outward.

</details>

## Next

Today's triage picks one specialist per issue; [Day 66: Supervisor & Parallel Workers with LangGraph](../Day_066_supervisor_parallel_workers/supervisor_parallel_workers.md) runs several workers on one issue and joins what they find.
