# Designing Tools: Schemas, Strict Mode & Descriptions

Ask Atlas what ORB-1202 means, and it searches the issue tracker, not the docs. Suppose its tools grew one at a time, and the one it picked was `lookup_issue`, described as "Look up an issue." Nothing told the model that error codes live in `error-codes.md`, so a code that looks like an issue key went to the wrong place.

## The big picture

```mermaid
flowchart TD
    P["Pydantic model of the arguments"] -->|"SDK helper"| T["Tool definition: name, description, strict schema"]
    T -->|"all the model sees, on every request"| M["Model"]
    M -->|"picks a tool, fills its arguments"| V{"Arguments make sense?"}
    V -->|"yes"| F["Your function"]
    V -->|"no"| E["Error that says what to do"]
    F -->|"result"| M
    E -->|"the model fixes its next call"| M
```

The model never sees your code or your database. It sees a **tool definition**: a name, a description you write, and a JSON Schema for the arguments. **Strict mode** makes the API guarantee the arguments match that schema. A **tool-choice eval** checks whether better names and descriptions really lead to better picks.

> **Coming from Software Engineering?** A tool is a public API whose only client reads the docs literally, on every call, and never asks a follow-up question. Building the schema from a Pydantic model is FastAPI building OpenAPI from type hints.

## How it works

The [Day 35](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md) loop stays the same. Only the tools change. Follow one question through: "Any open issues about jobs running twice on the DST change?"

### 1. Read a strict schema by hand

This is `search_issues` as strict mode wants it, trimmed from what today's code builds:

```json
{"type": "function", "name": "search_issues", "strict": true,
 "description": "Search Orbit's issue tracker for bug reports. Not for error codes.",
 "parameters": {"type": "object", "additionalProperties": false,
  "required": ["query", "state", "limit"],
  "properties": {
   "query": {"type": "string", "description": "Keywords, e.g. 'ran twice'"},
   "state": {"anyOf": [{"type": "string", "enum": ["open", "closed"]},
                       {"type": "null"}]},
   "limit": {"type": "integer", "minimum": 1, "maximum": 20}}}}
```

Strict mode has three rules. **Every field is in `required`.** **Every object says `additionalProperties: false`**, so the model can't invent a `"sort"` key. **Optional means nullable**: the model always sends `state`, and sends `null` when it wants no filter. For the DST question it must send all three keys: `{"query": "ran twice DST", "state": "open", "limit": 5}`.

> **Watch out:** Strict mode checks shape, not facts. `{"issue_id": 99999}` is a valid integer, though Orbit has 240 issues, and a rule like "`since` before `until`" can't be written in the schema. Your function still checks both and returns an error that says what to do.

### 2. From a Pydantic model to a tool

You won't write that JSON. The OpenAI SDK's `pydantic_responses_function_tool(Model, name=..., description=...)` builds it with strict on. Call `client.responses.parse()` with it, and each `function_call` item comes back with `parsed_arguments`: an instance of the same model. So Pydantic describes the arguments going out and checks them coming back.

| Pydantic field | In the strict schema |
|---|---|
| `query: str` | `"type": "string"`, in `required` |
| `state: Literal["open", "closed"] \| None = None` | `anyOf` the enum and `null`; still in `required` |
| `limit: int = Field(5, ge=1, le=20)` | `minimum` 1, `maximum` 20; the default is a hint, and the model still sends a number |
| `Field(description=...)` | the field's `description`: the words the model reads |
| `labels: dict[str, str]` | an open object, which strict can't express; use a list of `{name, value}` objects |

### 3. Apply the design checklist

Each row fixes a way the old tools failed:

| Part | Rule | Atlas, before → after |
|---|---|---|
| Name | One `verb_resource` scheme | `search`, `lookup_issue` → `search_docs`, `search_issues` |
| Description | What it covers, when not to use it, one example | "Look up an issue." → "Bug reports and user questions. Not for error codes: use search_docs." |
| Arguments | Enums and bounds over free text | `q: str` → `state` of open, closed or null; `limit` from 1 to 20 |
| Output | Short by default, with the next call to make | full issue bodies → ids and titles, plus "call get_issue for the body" |
| Error | Say what went wrong and what to try | `KeyError: 'retries'` → "No doc 'retries'. Closest: 'retries-and-backoff'." |

The "when not" line fixes the ORB-1202 miss. Tool output is input tokens on the next turn, so short outputs save money on every call. [Day 37](../../Phase_4_Tools_and_MCP/Day_037_robust_tool_execution/robust_tool_execution.md) turns these errors into a standard envelope.

### 4. Measure with a tool-choice eval

Design rules are guesses until you measure them. Write 20 questions, each labelled with the tool a careful person would pick, or none. Then score each toolset with an exact-match check on the tool name, as in [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md). Keep the model and instructions the same, so only the tools change.

```mermaid
flowchart TD
    C["20 questions, each labelled with the right tool or none"] --> A["Old tools: search, lookup_issue, …"]
    C --> B["New tools: search_docs, search_issues, …"]
    A -->|"same model, same instructions"| SA["about 12 of 20 right (illustrative)"]
    B -->|"same model, same instructions"| SB["about 18 of 20 right (illustrative)"]
```

A typical old miss is "What does ORB-1202 mean?" sent to `lookup_issue`; a new one is "How does Orbit handle cron across DST?" sent to `search_issues`. Run each case about three times and compare the ranges, because 20 cases are noisy ([A12: Eval Metrics Basics](../../Appendix_Primers/A12_eval_metrics_basics.md)). Longer descriptions add input tokens to every request; the eval tells you whether they earn them.

## The code

```python
# script_id: day_036_tool_design/strict_tool
# run: needs key · uv add "openai>=3.46,<4" pydantic
import json
import os
from typing import Literal

from openai import OpenAI, pydantic_responses_function_tool
from pydantic import BaseModel, Field

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")


class SearchDocsArgs(BaseModel):
    query: str = Field(description="Keywords, an ORB-xxxx code or a config key")


class SearchIssuesArgs(BaseModel):
    query: str = Field(description="Keywords, e.g. 'ran twice'")
    state: Literal["open", "closed"] | None = Field(
        None, description="open or closed only; null for both")
    limit: int = Field(5, ge=1, le=20, description="Most issues to return")


tools = [
    pydantic_responses_function_tool(
        SearchDocsArgs, name="search_docs",
        description="Search Orbit's docs: how things work, config keys and "
                    "what ORB-xxxx error codes mean. Not for bug reports."),
    pydantic_responses_function_tool(
        SearchIssuesArgs, name="search_issues",
        description="Search Orbit's issue tracker for bug reports and user "
                    "questions. Not for error codes: use search_docs."),
]
required = tools[1]["parameters"]["required"]
print("strict:", tools[1]["strict"], "| required:", json.dumps(required))

resp = OpenAI().responses.parse(
    model=MODEL, tools=tools, parallel_tool_calls=False,
    input="Any open issues about jobs running twice on the DST change?")
for item in resp.output:
    if item.type == "function_call":
        print(item.name, repr(item.parsed_arguments))
```

```text
Output pending: filled from a recorded run.
```

The first line, printed before any call, shows every field in `required`. The last should name `search_issues` with a `SearchIssuesArgs` that has `state='open'`: the description steered the pick, and strict mode shaped the arguments. Change the question to "What does ORB-1202 mean?" and it should pick `search_docs`.

Cost: well under $0.01 on gpt-6-luna, a few hundred tokens in at $0.10 per 1M (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A model keeps calling search_issues for \"What does ORB-1202 mean?\", though error codes are in the docs. What fix is most likely to work?",
   "options": ["Switch to a bigger model", "Say in each tool's description what it covers and when to use the other one", "Add more fields to search_issues"],
   "answer": 1, "why": "The description is the prompt for picking a tool. A \"not for error codes: use search_docs\" line points the model to the right one."},
  {"q": "You want a strict tool's state argument to be optional. What should its schema say?",
   "options": ["Leave state out of required", "List state in required, and let it be an enum or null", "Give it a default and drop it from properties"],
   "answer": 1, "why": "Strict mode needs every field in required. Optional means the model always sends the key, with null for no value."},
  {"q": "A strict get_issue tool receives {\"issue_id\": 99999}, but the tracker has only 240 issues. Whose job is it to catch this?",
   "options": ["Strict mode's: it let a bad id through, so file a bug", "Your tool's: strict checks shape, not facts, so it returns \"no such issue; search first\"", "The model's: it ignored the schema"],
   "answer": 1, "why": "99999 is a valid integer, so the schema is met. Only your code knows which issues exist, and its error tells the model what to try next."}
]}
```

<details><summary>Go deeper: when the toolset grows</summary>

Every tool definition is input tokens on every request, and each extra tool is one more choice the model can get wrong. Three habits help as the list grows:

- **Namespace by source** once tools from different systems mix: `orbit_search_issues` and `github_search_issues`, not two tools named `search_issues`. MCP servers ([Day 39](../../Phase_4_Tools_and_MCP/Day_039_mcp_clients/mcp_clients.md)) are where this usually starts.
- **Merge tools that are always called together.** If every `get_issue` is followed by `get_comments`, one `get_issue` with an `include` list saves a turn.
- **Split by side effect, not by table.** A read tool and a write tool on the same data stay separate, so Day 37 can ask before the write.

For very large toolsets, OpenAI's hosted tool search lets the model load definitions only when it needs them; the SDK helper takes a `defer_loading` flag for it (⚠ verify against current docs before you rely on it).

</details>

## Next

These tools answer at once and never fail or change anything; [Day 37: Robust Tool Execution: Parallel Calls, Errors & Approvals](../../Phase_4_Tools_and_MCP/Day_037_robust_tool_execution/robust_tool_execution.md) handles tools that are slow, fail or have side effects.
