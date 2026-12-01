# Function Calling: The Tool Loop

Ask Atlas whether anyone has hit ORB-1101 before, and it makes up an answer, because it can't see the issue
tracker. The tracker holds 10 issues with that error code, and the model has no way to look them up.

## The big picture

```mermaid
flowchart TD
    Q["Your code: the question + a tool list"] --> M["Model"]
    M -->|"function call: search_issues"| R["Your code runs search_issues"]
    R -->|"the result, sent back"| C{"Your code: turns left?"}
    C -->|yes| M
    C -->|no| S["Stop: no answer within the cap"]
    M -->|"a plain answer"| A["Answer"]
```

With **function calling**, you tell the model which tools it may ask for. The model never runs your code. It
replies with a **function call**, a tool's name and its arguments; your code runs the tool and sends the result
back. Each call to the model is a **turn**, and the **tool loop** repeats turns until the model answers or your
cap stops it.

> **Coming from Software Engineering?** It's a remote procedure call with the roles flipped: the model is the
> client, your app is the server, and the `call_id` pairs each reply with its request.

## How it works

### 1. One tool call by hand

A maintainer asks about a video job that runs twice. Here is the whole exchange as the list of items the API
sees:

```json
[
  {"role": "user", "content": "Our video transcode job runs twice, ORB-1101. Seen before?"},
  {"type": "function_call", "call_id": "call_1", "name": "search_issues",
   "arguments": "{\"query\": \"video transcode ORB-1101\"}"},
  {"type": "function_call_output", "call_id": "call_1",
   "output": "[{\"id\": 22, ...}, {\"id\": 176, ...}, {\"id\": 223, ...}]"},
  {"type": "message", "role": "assistant",
   "content": "Yes: #223 is the same. Raise lease_seconds above the job's length."}
]
```

Item 1 is yours and item 2 is the model's: a request, not an answer, with `arguments` as a JSON *string*.
Your code runs the search and adds item 3 with the **same** `call_id`. On turn 2 the model reads it and
writes item 4.

### 2. The function tool definition

The model learns about `search_issues` only from this entry in `tools`:

```json
{"type": "function", "name": "search_issues", "strict": true,
 "description": "Find past Orbit issues whose title has any query word.",
 "parameters": {"type": "object", "required": ["query"],
                "properties": {"query": {"type": "string"}},
                "additionalProperties": false}}
```

`parameters` is a JSON Schema, as in
[Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md). The entry is
flat, with no nested `"function"` object as in older Chat Completions code. Send `strict: true` and the
arguments always match the schema. Strict mode needs every property in `required` and
`additionalProperties: false`.

### 3. Run the call, send the output back

On turn 2 the model must see its own items as well as your results. You have two ways to get them there:

| On turn 2, you send… | A manual list (the default) | `previous_response_id` |
|---|---|---|
| The question | yes | no: the server kept it |
| Everything in `resp.output`: the function calls, and any reasoning items | yes, all of it | no: the server kept it |
| One `function_call_output` per call | yes | yes |

The model may ask for several calls in one turn, so answer each one and match by `call_id`, not by position.
Either way, every earlier token is billed again
([Day 8](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md)).

> **Watch out:** Append `resp.output` before your outputs. If the API gets an output whose call it can't see,
> or a call with no output, it rejects the request.

### 4. Steer with tool_choice

By default the model decides whether to call a tool. `tool_choice` overrides that, turn by turn:

| `tool_choice` | The model must… | Use it when |
|---|---|---|
| `"auto"` (the default) | answer, or call any tools | most turns |
| `"required"` | call at least one tool | an answer has to rest on data |
| `"none"` | answer without tools | a last "sum up what you found" turn |
| `{"type": "function", "name": "search_issues"}` | call that one tool | you already know the lookup |

A forced choice holds on every turn you send it. Send `"required"` on turn 1 only, or the model can never
answer.

### 5. Cap the loop

```mermaid
stateDiagram-v2
    state "Turn N: send the whole history" as Turn
    state "Answered: no function call" as Done
    state "Stopped: turn 5 still asked for a tool" as Cap
    [*] --> Turn
    Turn --> Turn: the call and its result join the history
    Turn --> Done: the model answers
    Turn --> Cap: N = 5 and still no answer
    note right of Turn
        Each turn re-sends everything so far,
        so turn 5 costs more than turn 1
    end note
```

Ask about a "quantum broker" no issue mentions, and the model may keep rephrasing its search. With no cap
(`while True:`), every turn re-sends a longer history, on your bill. With one, the run ends in a labelled
stop, `[stopped: 5 turns without an answer]`. The answer is the model's choice; the stop is your code's.
[Day 48](../../Phase_6_Agents/Day_048_first_agent/first_agent.md) adds token and time budgets.

## Try it

```toy flow-stepper
{"title": "Find the turn cap that lets the model answer",
 "hint": "One run of the ORB-1101 question, with one tool.",
 "actors": ["model", "your code", "tool"],
 "steps": [
  {"from": "your code", "to": "model", "label": "turn 1: question + tool", "note": "The tool list names search_issues. The model can't run it."},
  {"from": "model", "to": "your code", "label": "call search_issues", "note": "call_id call_1, arguments {\"query\": \"video transcode ORB-1101\"}."},
  {"from": "your code", "to": "tool", "label": "search_issues(query)"},
  {"from": "tool", "to": "your code", "label": "#22, #176, #223"},
  {"from": "your code", "to": "model", "label": "turn 2: + call + output", "note": "The output carries call_id call_1."},
  {"from": "model", "to": "your code", "label": "answer: same as #223", "note": "No function call this time, so the loop ends."}
 ],
 "turns": {"min": 1, "max": 5, "step": 1, "initial": 1},
 "stopNote": "The tool ran, but the model never saw its result, so there's no answer."}
```

Each arrow is a message; each message to the model is a turn. Press **Run to the end**: with 1 model turn
allowed, the run stops before message 5, after the search has already run. Raise **model turns allowed**
until the model answers.

## The code

```python
# script_id: day_035_function_calling/tool_loop
# run: needs key · uv add "openai>=3.46,<4"
import json
import os

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
MAX_TURNS = 5

ISSUES = [  # stand-in: 5 past Orbit issues typed in; R3 searches the tracker
    {"id": 4, "title": "Monthly statement job runs twice, customers get "
     "two emails", "fix": "ORBIT_LEASE=900 (Orbit 2.x)"},
    {"id": 22, "title": "Same job runs on two workers at once "
     "(video transcode)", "fix": "ORBIT_LEASE=1200 (Orbit 2.x)"},
    {"id": 113, "title": "orbit doctor fails: heartbeat_seconds (120) <= "
     "lease_seconds (300) / 3", "fix": "heartbeat_seconds back to 30"},
    {"id": 176, "title": "Long nightly export job runs twice: ORB-1101 "
     "LeaseExpired then a second worker picks it up",
     "fix": "lease_seconds 900, heartbeat_seconds 30"},
    {"id": 223, "title": "20-minute video transcode job runs twice on two "
     "workers (ORB-1101)", "fix": "lease_seconds 1800, heartbeat_seconds 30"},
]
SEARCH_ISSUES = {  # the function tool: all the model sees of your code
    "type": "function", "name": "search_issues", "strict": True,
    "description": "Find past Orbit issues whose title has any query word.",
    "parameters": {"type": "object", "required": ["query"],
                   "properties": {"query": {"type": "string"}},
                   "additionalProperties": False},
}

def search_issues(query: str) -> list[dict]:
    words = query.lower().split()
    return [issue for issue in ISSUES
            if any(word in issue["title"].lower() for word in words)]

def run_tool_loop(question: str) -> str:
    client = OpenAI()
    items = [{"role": "user", "content": question}]
    for turn in range(1, MAX_TURNS + 1):  # the cap: one model call per turn
        resp = client.responses.create(
            model=MODEL, input=items, tools=[SEARCH_ISSUES])
        items += resp.output  # the model's calls (and reasoning) go back
        calls = [item for item in resp.output if item.type == "function_call"]
        if not calls:
            return resp.output_text  # no call: the model has answered
        for call in calls:  # answer every call, matched by call_id
            args = json.loads(call.arguments)  # a JSON string
            found = search_issues(**args)
            print(f"turn {turn}: {call.name}({call.arguments})"
                  f" -> {[issue['id'] for issue in found]}")
            items.append({"type": "function_call_output",
                          "call_id": call.call_id,
                          "output": json.dumps(found)})
    return f"[stopped: {MAX_TURNS} turns without an answer]"

print(run_tool_loop("Our video transcode job runs twice, with ORB-1101 "
                    "in the logs. Seen before? What fixed it?"))
```

```text
Output pending: filled from a recorded run.
```

What to look for: a `turn 1: search_issues(...)` line with the ids it found, then an answer that names #223 or
#22 and its fix. Your code ran the search; the model only asked for it.

Cost: under $0.01 on gpt-6-luna (prices as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A model's reply holds a function_call item for search_issues. What has happened to your issue database so far?",
   "options": ["The model queried it, read-only", "Nothing: the model only asked, and your code decides whether to run it", "The API ran the function on the provider's servers"],
   "answer": 1, "why": "The model never runs your code. It names a tool and its arguments; your code runs it, or refuses, and sends the result back."},
  {"q": "A tool loop keeps its own input list. Its second request is rejected: the API can't find the call that an output answers. What's the likely cause?",
   "options": ["The call_id should be a number", "The tool returned JSON instead of plain text", "The model's function_call items were never sent back, so the API can't see the calls"],
   "answer": 2, "why": "With a manual list, every call item from resp.output goes back before its output; each output answers a call by its call_id."},
  {"q": "A tool loop sends tool_choice=\"required\" on every turn, and every run hits its turn cap. Why?",
   "options": ["The model must call a tool on every turn, so it can never answer", "\"required\" turns off parallel calls", "The cap counts tool calls, not model turns"],
   "answer": 0, "why": "A forced choice holds on each turn it's sent; send it on turn 1 only, then go back to \"auto\"."}
]}
```

## Next

The model picked `search_issues` because it was the only tool. With ten tools, names, schemas and
descriptions decide whether it picks the right one:
[Day 36: Designing Tools: Schemas, Strict Mode & Descriptions](../Day_036_tool_design/tool_design.md).
