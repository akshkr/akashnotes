# Building an MCP Server

An MCP server takes calls from clients you never wrote, with whatever inputs they send. Put Atlas's
search over Orbit's 45 doc pages behind one, and the first caller may ask for `k=50` results, or for the
page `../../.env`. So the server you build today is small, read-only, and checks every input.

## The big picture

```mermaid
flowchart TD
    C["Any MCP client: IDE, agent, your Day 39 client"] -->|"call search_docs"| S["Your MCP server"]
    S --> V{"Schema check: types and bounds"}
    V -->|"bad arguments"| E["Error result the model can read"]
    V -->|"ok"| H{"Your handler's own checks"}
    H -->|"raise ToolError"| E
    H -->|"ok"| D["Read-only data: docs, a read-only database"]
    D --> R["Result"]
```

An **MCP server** is the program on the other end of the
[Day 39](../Day_039_mcp_clients/mcp_clients.md) client: it lists tools and runs them. Two checks guard each
call. The SDK checks arguments against the **input schema**, the JSON Schema it builds from your type
hints. Your handler checks the rules a type can't hold, and fails with a **tool error**: a result marked
`is_error=True` whose message the model reads.

> **Coming from Software Engineering?** It's a small FastAPI service whose callers are models: decorators
> turn typed functions into endpoints, and type hints become the published schema.

## How it works

Trace one call through it: a coding agent asks Atlas's server why an Orbit job ran twice.

### 1. Write the contract by hand

Before any code, write down what a client will see. It's your public API, and
[Day 36](../Day_036_tool_design/tool_design.md)'s rules apply: a verb for a name, a description that says
when to use the tool, few arguments with bounds.

| Part | `search_docs` |
|---|---|
| Description | Find Orbit doc chunks by keyword. Returns up to k doc ids, best first. |
| Arguments | `query`: 2–200 characters · `k`: 1–5, default 2 |
| Returns | doc ids, such as `["leases-and-heartbeats", "troubleshooting-duplicates"]` |
| Errors | a message saying what to send instead |
| Changes anything? | no |

Once clients depend on these names, treat a rename as a breaking change and bump the server's `version`.

### 2. The first server

The Python SDK (`mcp` 2.x) gives you one class and one decorator. `MCPServer("atlas-docs",
version="0.1.0")` is the server, and `@mcp.tool()` (with the parentheses) turns a typed function into a
tool. The docstring becomes the description and the type hints become the schema. Here is what a client's
`list_tools()` gets back for `search_docs` (trimmed):

```json
{"name": "search_docs",
 "description": "Find Orbit doc chunks by keyword. Returns up to k doc ids, best first.",
 "input_schema": {"type": "object", "required": ["query"],
   "properties": {
     "query": {"type": "string", "minLength": 2, "maxLength": 200},
     "k": {"type": "integer", "minimum": 1, "maximum": 5, "default": 2}}}}
```

You wrote no JSON Schema: `Field(ge=1, le=5)` became `minimum` and `maximum`. `mcp.run()` serves it over
stdio. There, stdout is the protocol channel, so a stray `print()` breaks it; log to stderr.

### 3. Check every input, and say how to fix it

A model sends whatever its last step produced. Each kind of failure reaches it differently:

| What happened | What the model sees |
|---|---|
| `k=50` fails the schema | `is_error=True` and "Input should be less than or equal to 5"; your code never runs |
| Your handler raises `ToolError(...)` | `is_error=True` and your message |
| Your code crashes | `is_error=True` and only "Error executing tool search_docs"; the details stay in your logs |

Write the `ToolError` message for the model. "Invalid input" earns the same call again. "Query '??' has no
keywords. Try words like 'lease retry'." earns a fixed one.

> **Watch out:** the SDK blocks `../` in resource addresses, but not in tool arguments. A tool that opens
> `DOCS / doc_id` returns a file outside the folder for `doc_id="../secret.txt"`; check ids against the
> list of pages you have first.

### 4. Read-only by default

Any connected client can call any tool, as often as it likes. So start from "nothing here changes
anything":

| Capability | On the server? |
|---|---|
| Search the docs, read one page | yes, marked `read_only_hint=True` |
| Look up an issue in a database | yes, on a connection opened read-only (`mode=ro`, as in [Day 33](../../Phase_3_RAG/Day_033_text_to_sql/text_to_sql.md)) |
| Run any SQL the model writes | no: "starts with SELECT" on a writable connection isn't read-only |
| Label or close an issue | no: writes stay in your app, behind [Day 37](../Day_037_robust_tool_execution/robust_tool_execution.md)'s approvals |

`read_only_hint=True` is only a hint: a host may use it to skip its approval prompt. The spec tells clients to
distrust hints from servers they don't trust, so the hint describes and your code enforces.

### 5. Test it from a Python client

```mermaid
sequenceDiagram
    participant T as Your test
    participant S as MCPServer (same process)
    T->>S: list_tools()
    S-->>T: search_docs and its schema
    T->>S: call_tool("search_docs", query "why did my job run twice")
    S-->>T: ["leases-and-heartbeats", "troubleshooting-duplicates"]
    T->>S: call_tool("search_docs", query "??")
    S-->>T: is_error, "Query '??' has no keywords..."
```

`Client(mcp)` connects to the server object in the same process. Calls go through the same schema checks and
error handling as over a real transport, with no subprocess and no key, so it fits in pytest
([Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md)). It skips the
transport, so before shipping, launch the server once over stdio as Day 39 does.

R3 ([Day 61](../../Phase_6_Agents/Day_061_capstone_r3_investigator/capstone_r3_investigator.md)) ships a
server like this one, `atlas/mcp_server.py`, and its agent calls `search_docs` through it over stdio. If the
server can't start, R3 falls back to the same keyword search in-process.
[Day 74](../../Phase_8_Safety_and_Security/Day_074_least_privilege_mcp_security/least_privilege_mcp_security.md)
secures a server like this for remote clients.

## The code

```python
# script_id: day_040_mcp_servers/search_docs_server
# run: runs · uv add "mcp[cli]"
import asyncio
import re
from typing import Annotated

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

CHUNKS = {  # stand-in: Day 27 builds real search over the Orbit docs
    "leases-and-heartbeats": (
        "Leases let Orbit recover jobs from workers that crash, freeze or "
        "lose the network. They are also the main reason a job can run twice."),
    "troubleshooting-duplicates": (
        "This page explains why Orbit can run a job more than once and how "
        "to stop it from hurting."),
    "idempotency": 'Idempotency is how you make "more than once" harmless.',
    "retries-and-backoff": (
        "When a job attempt fails, Orbit schedules another attempt after a "
        "backoff delay."),
    "dead-letter-queue": "The DLQ exists so that failures are parked, not lost.",
}

def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))

mcp = MCPServer("atlas-docs", version="0.1.0", log_level="WARNING")

@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def search_docs(
    query: Annotated[str, Field(min_length=2, max_length=200)],
    k: Annotated[int, Field(ge=1, le=5)] = 2,
) -> list[str]:
    """Find Orbit doc chunks by keyword. Returns up to k doc ids, best first."""
    terms = words(query)
    if not terms:
        raise ToolError(f"Query {query!r} has no keywords. "
                        "Try words like 'lease retry'.")
    scores = {doc_id: len(terms & words(text))
              for doc_id, text in CHUNKS.items()}
    ranked = sorted(scores, key=scores.get, reverse=True)
    return [d for d in ranked if scores[d]][:k]

async def main() -> None:
    async with Client(mcp) as client:  # in-process: no subprocess
        tool = (await client.list_tools()).tools[0]
        k = tool.input_schema["properties"]["k"]
        print(tool.name, "read-only:", tool.annotations.read_only_hint,
              "k:", k["minimum"], "to", k["maximum"])
        for query in ["why did my job run twice", "??"]:
            result = await client.call_tool("search_docs", {"query": query})
            if result.is_error:
                print("error:", result.content[0].text)
            else:
                print("ok:", result.structured_content["result"])

asyncio.run(main())
```

```text
search_docs read-only: True k: 1 to 5
ok: ['leases-and-heartbeats', 'troubleshooting-duplicates']
error: Error executing tool search_docs: Query '??' has no keywords. Try words like 'lease retry'.
```

The first line is the contract the client discovered; the bounds came from `Field`. The good query gets two
doc ids, inside `structured_content["result"]` because a list return is wrapped in an object. The bad one gets
your message, which tells the model what to send next. `log_level="WARNING"` keeps the SDK's
INFO lines, such as a note for each failed call, off stderr.

Cost: $0. The code calls no model.

## Quick check

```toy quiz
{"questions": [
  {"q": "An MCP tool get_doc(doc_id) opens DOCS / doc_id. A client sends doc_id=\"../secret.txt\" and gets the file back. What's the fix?",
   "options": ["Mark the tool read_only_hint=True", "Check doc_id against the list of known pages before opening anything", "Strip \"../\" from doc_id before opening the file"],
   "answer": 1, "why": "The SDK checks types, not paths, for tool arguments. Stripping \"../\" can be dodged (\"....//\" becomes \"../\"), and a read-only hint doesn't stop a read. An allowlist of known ids means nothing else ever reaches the filesystem."},
  {"q": "Your MCP tool raises ToolError(\"Invalid input\"), and the model sends the same bad call three times in a row. What's the likely cause?",
   "options": ["The client drops tool errors", "The message doesn't say what was wrong or what to send instead", "Tool errors need a retry header"],
   "answer": 1, "why": "The model can only act on the message it reads. Naming the problem and a valid example turns a repeat into a corrected call."},
  {"q": "An MCP tool is marked read_only_hint=True and runs model-written SQL that starts with SELECT, on a read-write database connection. Is it read-only?",
   "options": ["Yes: the annotation makes the host refuse writes", "Yes: a SELECT can't change data", "No: the hint only describes it; open the connection read-only so the database refuses writes"],
   "answer": 2, "why": "Annotations are hints that clients may distrust, and a text check can be dodged. A read-only connection puts the refusal in the database engine itself."}
]}
```

## Next

Each tool now runs when a model asks for it, but nothing fixes the order of the steps.
[Day 41: Workflow Patterns: Chaining, Routing & Parallelization](../Day_041_workflow_patterns/workflow_patterns.md)
puts tools into flows where your code decides each step.
