# Serving LLM Apps with FastAPI

Ten maintainers ask Atlas at once, and the last stares at a blank screen for 20 seconds.
Each answer needs about 2 seconds of model time (illustrative), but the endpoint runs the calls one after
another and sends nothing until each answer is complete.

## The big picture

```mermaid
flowchart TB
    U["Browser or chat bot"] -->|"POST /v1/ask/stream"| H["async handler"]
    L["lifespan: one client per process"] -->|"shared with"| H
    H -->|"await, never block"| M["Model stream"]
    M -->|"deltas"| H
    H -->|"SSE events, as they arrive"| U
    P["Platform probes"] -->|"GET /healthz, /readyz"| H
```

An LLM endpoint spends seconds waiting on the model, so it must wait without blocking anyone else. FastAPI
runs every `async def` handler on one **event loop**: a single thread that switches to another request
whenever the current one awaits. The **lifespan** builds the shared client once at startup. **SSE**
(server-sent events) sends each piece of the answer to the browser the moment it exists.

> **Coming from Software Engineering?** It's a normal REST service whose handlers take seconds, not
> milliseconds. The probes are the liveness and readiness checks you'd give any Kubernetes service.

## How it works

### 1. The first endpoint: a typed contract

`POST /v1/ask` takes an `AskRequest`: a `question` of 1 to 2,000 characters and a `top_k` from 1 to 10.
FastAPI checks the JSON body against it before your handler runs, so bad input never reaches the model.

| Body sent | Status | Error `type` |
|---|---|---|
| `{"question": "What are the default values of lease_seconds and heartbeat_seconds?"}` | 200 | |
| `{"question": ""}` | 422 | `string_too_short` |
| a 3,000-character question | 422 | `string_too_long` |
| `{"question": "…", "top_k": 20}` | 422 | `less_than_equal` |

The cap on `question` also caps the prompt size, and with it the cost of one request. Client code should
branch on the stable `type`, never on the human-readable `msg`.
[HTTP, JSON & APIs](../../Appendix_Primers/A05_http_json_apis.md) explains 422 and the other status codes.

### 2. The lifespan holds one async client

```mermaid
flowchart TB
    A["Process starts"] --> B["Code before yield: build AsyncOpenAI(timeout=60)"]
    B --> C["yield: serve requests, all sharing app.state.client"]
    C -->|"SIGTERM or Ctrl+C"| D["Code after yield: await client.close()"]
    D --> E["Process exits"]
```

The lifespan is an async context manager passed as `FastAPI(lifespan=...)`. One client per process keeps
one pool of warm connections, and shutdown releases them. Older tutorials use `@app.on_event("startup")`,
which FastAPI deprecated in favour of the lifespan.

> **Watch out:** The sync `OpenAI()` client inside an `async def` handler raises no error, but each call
> holds the event loop: three 2-second calls finish at 2, 4 and 6 seconds, not all at about 2. Use
> `AsyncOpenAI` with `await`; if a library has no async version, write a plain `def` handler, which FastAPI
> runs in a worker thread.

### 3. Stream events over SSE

```text
event: status
data: {"step": "retrieved"}

event: token
data: {"text": "lease_seconds defaults"}

: ping

event: done
data: {}
```

SSE is one long HTTP response with the type `text/event-stream`. Each event is an `event:` line and a
`data:` line, ended by a blank line. A line starting with `:` is a comment that clients ignore: after 15
seconds without an event, FastAPI sends `: ping` itself, so proxies don't drop a quiet connection.

In FastAPI, mark the route `response_class=EventSourceResponse` and `yield` one `ServerSentEvent` per
event. `data=` sends JSON, so a plain string arrives in quotes; `raw_data=` sends text as it is. Each
`token` event carries one `response.output_text.delta` from the model stream of
[Day 13: Streaming Responses](../../Phase_2_Building_with_LLM_APIs/Day_013_streaming/streaming.md). An
agent run uses the same stream, with `tool_call` and `tool_result` events between the tokens.

### 4. Stop on disconnect, and at a deadline

```mermaid
sequenceDiagram
    participant C as Browser
    participant F as uvicorn + FastAPI
    participant H as Handler
    participant M as Model stream
    C->>F: POST /v1/ask/stream
    F->>H: start the generator
    H->>M: await the next delta
    M-->>H: delta
    H-->>C: event token
    C--xF: user closes the tab
    F->>H: CancelledError at the current await
    H->>M: finally: close the stream
```

When the client goes away, the server cancels your handler. `CancelledError` lands at the line that is
awaiting, and your `finally` block closes the model stream, so the model stops writing tokens nobody reads.
Never catch `CancelledError` and carry on.

A deadline bounds the whole stream: wrap each wait for the next delta in `asyncio.timeout_at()`, then send
an `error` event and `done`. Set the SDK's own timeout too: its default read timeout is 600 seconds,
longer than any user waits. [Async Python II](../../Appendix_Primers/A04b_async_python_concurrency.md)
covers timeouts and cancellation in depth.

### 5. Health and readiness probes

| Probe | Question it answers | What it checks | If it fails |
|---|---|---|---|
| `/healthz` (**liveness**) | Is the process alive? | Nothing beyond answering | The platform restarts it |
| `/readyz` (**readiness**) | Can it take traffic now? | Local parts: the index has docs, Redis answers | 503; traffic goes elsewhere, no restart |

Neither probe calls the model. Probes run every few seconds on every instance, so a model call there burns
quota all day, and one rate-limit spike marks every instance unready at once. Readiness still catches the
quiet failure: with an empty index, Atlas doesn't crash, it answers "I don't know" to everything.

## The code

```python
# script_id: day_077_fastapi_serving/sse_app
# run: runs · uv add fastapi httpx2
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

QUESTION = "What are the default values of lease_seconds and heartbeat_seconds?"
DELTAS = ["lease_seconds defaults", " to 300 and heartbeat_seconds", " to 30."]

async def fake_model(question: str) -> AsyncIterator[str]:  # stand-in: D13
    for delta in DELTAS:
        await asyncio.sleep(0.01)  # awaiting frees the loop for other requests
        yield delta

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.model = fake_model  # real app: an AsyncOpenAI client
    app.state.doc_ids = ["configuration-reference", "leases-and-heartbeats"]
    yield  # serve requests; the real app closes its client after this

app = FastAPI(lifespan=lifespan)

@app.get("/readyz")
async def readyz(request: Request) -> dict:
    if not request.app.state.doc_ids:  # local checks only, never the model
        raise HTTPException(503, "index is empty")
    return {"status": "ready"}

@app.post("/v1/ask/stream", response_class=EventSourceResponse)
async def ask_stream(body: AskRequest, request: Request):
    yield ServerSentEvent(event="status", data={"step": "retrieved"})
    deltas = request.app.state.model(body.question)
    deadline = asyncio.get_running_loop().time() + 30
    try:
        while True:
            async with asyncio.timeout_at(deadline):  # times the wait only
                delta = await anext(deltas, None)
            if delta is None:
                break
            yield ServerSentEvent(event="token", data={"text": delta})
    except TimeoutError:
        yield ServerSentEvent(event="error", data={"code": "timeout"})
    finally:
        await deltas.aclose()  # runs on a disconnect too: stops the model
    yield ServerSentEvent(event="done", data={})

with TestClient(app) as http:  # runs the lifespan; calls the app in-process
    print("readyz:", http.get("/readyz").json())
    ask = {"question": QUESTION}
    with http.stream("POST", "/v1/ask/stream", json=ask) as r:
        for line in r.iter_lines():
            print(line)
```

```text
readyz: {'status': 'ready'}
event: status
data: {"step": "retrieved"}

event: token
data: {"text": "lease_seconds defaults"}

event: token
data: {"text": " to 300 and heartbeat_seconds"}

event: token
data: {"text": " to 30."}

event: done
data: {}

```

`TestClient` runs the lifespan and calls the app in-process, so no server is left running and no key is
needed. The timeout wraps only the wait for the next delta, never the `yield`. R5's `sse_stream()` in
[the R5 folder](../../releases/r5/) (`atlas/api/events.py`) wraps this same loop, adding event ids and a
log line when a client leaves.

## Quick check

```toy quiz
{"questions": [
  {"q": "A FastAPI LLM endpoint is async def and calls the sync OpenAI() client. With 10 users at once, the last answer takes about 10 times as long as the first, and nothing errors. What's the likely cause?",
   "options": ["The provider is rate-limiting the requests", "Each sync call holds the event loop, so the requests run one at a time", "SSE buffers every answer until the stream ends"],
   "answer": 1, "why": "A blocking call inside async def never gives the loop back. Use AsyncOpenAI with await, or a plain def handler that FastAPI runs in a worker thread."},
  {"q": "To prove an LLM service really works, its readiness probe sends a short prompt to the model. What goes wrong during a burst of 429 rate-limit errors?",
   "options": ["Every instance fails readiness at once, so the platform has nowhere to send traffic", "Only the instance that got the 429 restarts", "Nothing, because probes don't count against quota"],
   "answer": 0, "why": "All instances share the provider's limits, so they all turn unready together. Readiness should check local parts only, such as the index and Redis."},
  {"q": "A FastAPI route sends tokens with ServerSentEvent(data=\"Hel\"), and the browser shows the quotes: \"Hel\". Why?",
   "options": ["The browser's SSE parser adds quotes", "data= always JSON-encodes its value; raw_data= sends the text as it is", "SSE can only carry JSON objects"],
   "answer": 1, "why": "Either parse every data line as JSON on the client, or send plain text with raw_data=. Mixing the two is what breaks."}
]}
```

<details><summary>Go deeper: SSE or WebSockets, and the worker threads</summary>

SSE only goes from server to client, which is all a streamed answer needs. It's plain HTTP, so curl, load
balancers and most proxies handle it without special setup, and it works on `POST` with a JSON body. The
browser's built-in `EventSource` only sends `GET`, so web clients usually read a `POST` stream with
`fetch()`. WebSockets earn their extra setup when the client must talk mid-stream, such as stopping a
voice reply; [Day 79](../../Phase_9_Production/Day_079_chat_uis_streaming/chat_uis_streaming.md) picks
between the two for Atlas's chat.

A plain `def` handler runs in a worker thread from a shared pool, 40 threads by default (anyio's
limiter). The 41st slow request waits for a free thread. That's why LLM routes use `async def` with an
async client, and keep `def` for the odd library that has no async version.

</details>

## Next

The stream lives and dies with one connection, so a ten-minute triage run needs work that outlives the
request: [Day 78: Async Jobs & Long-Running Work](../../Phase_9_Production/Day_078_async_jobs/async_jobs.md).
