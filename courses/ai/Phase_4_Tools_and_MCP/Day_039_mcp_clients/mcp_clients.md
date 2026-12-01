# MCP: Connecting to Tool Servers

Three apps that each need three Orbit systems means nine pieces of glue code. The Atlas CLI, an IDE plugin
and the agent you'll build on Day 48 all want Orbit's error codes, release notes and docs. Each would wire
them up its own way.

## The big picture

```mermaid
flowchart LR
    A["Atlas CLI"] -->|"MCP"| S["orbit-errors server, written once"]
    I["IDE plugin"] -->|"MCP"| S
    G["Atlas agent"] -->|"MCP"| S
    S -->|"reads"| D["Orbit error codes"]
```

**MCP** (Model Context Protocol) is a standard socket for tools. An **MCP server** is a program that offers
tools in that standard shape. A **host** is the app the user talks to, which owns the model. Each system
ships one server and each host speaks one protocol, so three apps and three systems need six pieces, not nine.

> **Coming from Software Engineering?** MCP is to tools what LSP (Language Server Protocol) is to editors:
> any editor that speaks LSP gets autocomplete from any language's server.

## How it works

### 1. A conversation by hand

Before any code, here's what an app and the `orbit-errors` server say to each other, simplified. Field
names are spelled as the Python SDK spells them.

```text
app → server   tools/list
server → app   tools: [{name: "explain_error",
                 description: "Name an Orbit error code, such as 'ORB-1301'.",
                 input_schema: {properties: {code: {type: "string"}}}}]
app → server   tools/call {name: "explain_error",
                           arguments: {code: "ORB-1301"}}
server → app   content: [{type: "text", text: "RetryExhausted"}],
               is_error: false
```

Discovery comes first, so the app never hard-codes what a server can do. Each tool brings its own JSON
Schema, the same `parameters` you wrote by hand on
[Day 35](../Day_035_function_calling/function_calling.md).

### 2. Hosts, clients and servers

Inside the host, an **MCP client** is one connection to one server; a host with three servers runs three
clients. A server can offer three kinds of thing:

| Primitive | Who picks it | Orbit example |
|---|---|---|
| **Tool** | The model, mid-task: a verb | `explain_error(code)` |
| **Resource** | The app: data at an address, loaded into context | `orbit://docs/leases-and-heartbeats` |
| **Prompt** | The user, from a menu: a message template | "Summarize this release for users" |

Most servers ship tools, and tools are what your Day 35 loop already understands, so today uses only tools.

### 3. Two transports

A **transport** is how the messages travel between client and server.

| Transport | Where the server runs | How messages travel | Use it for |
|---|---|---|---|
| **stdio** | A child process the host starts | The server's stdin and stdout | Tools on your own machine |
| **Streamable HTTP** | A web service, usually at a `/mcp` path | HTTP requests | Shared or remote servers |

The older HTTP+SSE transport is deprecated. In the Python SDK, `Client` picks the transport from what you
give it: launch settings start a child process, and a URL string connects over HTTP.

### 4. Your own Python client

```mermaid
sequenceDiagram
    participant C as Your client
    participant S as orbit-errors (child process)
    C->>S: start it, talk over stdin and stdout
    C->>S: list_tools()
    S-->>C: explain_error(code: string)
    C->>S: call_tool("explain_error", {code: "ORB-1301"})
    S-->>C: "RetryExhausted", is_error false
    C->>S: call_tool("explain_error", {error: "ORB-1301"})
    S-->>C: "Field required", is_error true
```

The second call sends a wrong argument name, as a model sometimes does. The server doesn't crash and the
client doesn't raise: a failed call is a normal result with `is_error` set, like the error envelopes of
[Day 37](../Day_037_robust_tool_execution/robust_tool_execution.md). MCP clients are async, so this is
`asyncio` code ([Async Python I](../../Appendix_Primers/A04a_async_python_basics.md) covers `async with`).

### 5. A remote server through the Responses API

Like the built-in tools of [Day 38](../Day_038_built_in_tools/built_in_tools.md), you can hand a remote MCP
server to the Responses API, and OpenAI's servers list and call its tools for you. Say `orbit-errors` ran
at a public address (this one is an example):

```text
tools=[{"type": "mcp",
        "server_label": "orbit_errors",
        "server_url": "https://mcp.example.com/mcp",
        "allowed_tools": ["explain_error"],
        "require_approval": "always"}]
→ output ends with an mcp_approval_request item, and no answer yet
reply: previous_response_id=resp.id,
       input=[{"type": "mcp_approval_response", "approve": True,
               "approval_request_id": item.id}]
```

Approval is required by default: before OpenAI sends data from your conversation to a third-party server,
someone says yes. `allowed_tools` keeps a 30-tool server down to the one you need. Because OpenAI makes the
connection, the server can't be on `localhost`; for that, use your own client from step 4.

> **Watch out:** A server's tool descriptions go straight into the model's context, and the server can
> change them after you've added it. The official MCP Registry lists servers but does no security scanning,
> so connect only servers you've reviewed and pin their versions
> ([Day 74](../../Phase_8_Safety_and_Security/Day_074_least_privilege_mcp_security/least_privilege_mcp_security.md)
> covers the attacks).

## The code

```python
# script_id: day_039_mcp_clients/first_client
# run: runs · uv add "mcp[cli]"
import asyncio
import sys

from mcp import Client, StdioServerParameters
from mcp.server import MCPServer

# stand-in: Day 40 builds a real server
server = MCPServer("orbit-errors")
CODES = {"ORB-1101": "LeaseExpired", "ORB-1301": "RetryExhausted"}


@server.tool()
def explain_error(code: str) -> str:
    """Name an Orbit error code, such as 'ORB-1301'."""
    return CODES.get(code, "unknown code")


async def main() -> None:
    # Start this same file again, with --serve, as a child process.
    params = StdioServerParameters(
        command=sys.executable, args=[__file__, "--serve"])
    async with Client(params) as mcp_client:
        print("protocol:", mcp_client.protocol_version)

        listed = await mcp_client.list_tools()
        for tool in listed.tools:
            print("tool:", tool.name, "-", tool.description)
            print("arguments:", tool.input_schema["properties"])

        for args in [{"code": "ORB-1301"}, {"error": "ORB-1301"}]:
            result = await mcp_client.call_tool("explain_error", args)
            first_line = result.content[0].text.splitlines()[0]
            print(f"call {args}: is_error={result.is_error}")
            print("  ", first_line)


if "--serve" in sys.argv:
    server.run()  # stdio: stdout carries the protocol, so never print here
else:
    asyncio.run(main())
```

```text
protocol: 2026-07-28
tool: explain_error - Name an Orbit error code, such as 'ORB-1301'.
arguments: {'code': {'title': 'Code', 'type': 'string'}}
call {'code': 'ORB-1301'}: is_error=False
   RetryExhausted
call {'error': 'ORB-1301'}: is_error=True
   Error executing tool explain_error: 1 validation error for explain_errorArguments
```

The client learned the tool's name, description and schema from the server, never from its own code. The
server's log line about the bad call went to stderr, because stdout belongs to the protocol.

## Quick check

```toy quiz
{"questions": [
  {"q": "You give the Responses API an mcp tool with server_url set to http://localhost:8000/mcp, and the call fails. What's the likely cause?",
   "options": ["Remote MCP tools need a Streamable HTTP server on port 443", "OpenAI's servers make the connection, and they can't reach your laptop", "The server must be listed in the official MCP Registry first"],
   "answer": 1, "why": "With the hosted mcp tool, OpenAI calls the server, so it needs a public address. For a local server, run your own MCP client."},
  {"q": "You add print() calls to debug a stdio MCP server, and the client starts logging 'Invalid JSON' errors. Why?",
   "options": ["stdout carries the protocol messages, so the prints corrupt them", "The SDK turns print() off inside MCP tool functions", "stdio servers can only send one message per call"],
   "answer": 0, "why": "Over stdio, every byte on stdout must be a protocol message. Log to stderr instead."},
  {"q": "A Responses call with a remote MCP server ends with an mcp_approval_request item and no answer. What should your code do?",
   "options": ["Retry the same request until an answer comes back", "Send an mcp_approval_response, with previous_response_id pointing at that response", "Treat it as an error from the MCP server"],
   "answer": 1, "why": "Approval is required by default. Someone says yes or no, and your reply picks up where that response stopped."}
]}
```

<details><summary>Go deeper: the 2026 protocol is stateless</summary>

MCP has dated revisions, and the current one, **2026-07-28**, changed how a connection starts
([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)). Older revisions opened
with an `initialize` handshake and kept a session, tracked with an `Mcp-Session-Id` header. Now every
request carries its protocol version and client capabilities in `_meta`, so there's no handshake and no
session. A client learns what a server offers with `server/discover`, which every server must implement.
If a server needs state, such as an open search, it hands back an id as an ordinary tool argument.

Many tutorials still show the handshake. The SDK's `Client` handles both: by default it tries
`server/discover` and falls back to `initialize` for older servers, which is why the script prints the
protocol version it agreed on. Roots, Sampling and Logging are deprecated in this revision, and `ping` is
removed.

</details>

## Next

Today's server was a six-line stand-in that accepts any string; designing one with clear errors and
read-only tools is [Day 40: Building an MCP Server](../Day_040_mcp_servers/mcp_servers.md).
