# Chat UIs & Streaming Transports

A chat that stays blank until the whole answer is ready feels broken, even if it's right. R2's page
from [Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md) called `ask()` inside the
Gradio process, so the model key lived in the UI, and Stop couldn't reach the model. Ask it why the 3.2.0
dashboard login loops behind nginx (issue #209), and nothing shows until the last word is written.

## The big picture

```mermaid
flowchart TD
    U["Browser"] -->|"a question"| G["Gradio UI: no model key"]
    G -->|"POST /v1/ask/stream"| A["Atlas API (Day 77): key, auth, traces"]
    A -->|"calls"| M["Model"]
    A -->|"SSE events: status, token, citation"| G
    G -->|"safe_markdown(), then draw"| U
```

The UI is a **thin client**: it calls your API and draws what comes back, nothing more. The answer
arrives as **SSE** (server-sent events), the one-way stream that
[Day 77](../Day_077_fastapi_serving/fastapi_serving.md) serves. A **WebSocket** is the other choice: one
open connection that carries messages both ways. Either way, model text is untrusted, so it is made safe
before it's drawn.

> **Coming from Software Engineering?** It's a backend-for-frontend: a thin server that only talks to
> your API. Like a dashboard on your REST service, it holds no database password and no business rules.

## How it works

### 1. Radio or phone call

SSE is a radio: once you tune in, the server talks and you listen. A WebSocket is a phone call: either
side can speak at any time, including "stop" while the other is mid-sentence.

| Atlas feature | Does the client talk mid-stream? | Transport |
|---|---|---|
| Stream an answer's words | no | SSE |
| Show agent steps ("searching the docs") | no | SSE |
| Stop the answer | only to hang up | SSE, then close the connection |
| Cancel, then ask again on the same connection | yes | WebSocket |
| Voice: audio both ways ([Day 81](../Day_081_voice_realtime/voice_realtime.md)) | yes | WebSocket |

Most rows are one-way, so default to SSE. When the client must talk while the server streams, the endpoint
has this shape (FastAPI, checked against its test client):

```python
# script_id: day_079_chat_uis_streaming/ws_shape
# fragment
@app.websocket("/v1/ws/chat")
async def ws_chat(ws: WebSocket):
    await ws.accept()
    while True:
        msg = await ws.receive_json()  # an "ask" or a "cancel"
        if msg["type"] == "ask":
            task = asyncio.create_task(stream_answer(ws, msg["question"]))
        elif msg["type"] == "cancel":
            task.cancel()  # stop this answer; the socket stays open
```

R5 leaves this route out: the socket has no auth yet, and
[Day 83](../Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md)'s API keys cover only the HTTP
routes.

### 2. The UI calls the API, not the model

Trace issue #209's question through the chat:

```mermaid
sequenceDiagram
    participant U as Browser
    participant G as Gradio chat_fn
    participant A as Atlas API
    U->>G: Why does the dashboard login loop behind nginx?
    G-->>U: step "Searching the docs" with a spinner
    G->>A: POST /v1/ask/stream
    A-->>G: status: found dashboard-auth-oidc
    A-->>G: token, token, token
    G-->>U: the full text so far, after each token
    A-->>G: citation: dashboard-auth-oidc
```

`chat_fn` is a **generator**, a function that hands back values one at a time with `yield`. Gradio
redraws the message on each yield, so yield the full text so far: yield only the new word and the reader
sees one flickering word. Streamlit can do the same with `st.write_stream`, but it reruns your whole script
on every click, so chat state must live in `st.session_state`.

### 3. Draw steps, sources and text safely

Each event type has its own place on screen:

| Event | What the chat shows |
|---|---|
| `status` | a collapsible step: `gr.ChatMessage` with `metadata={"title": …, "status": "pending"}` shows a spinner; `"done"` closes it |
| `token` | the answer, after `safe_markdown()` |
| `citation` | a source line, with the doc id as inert code |

[Day 71](../../Phase_8_Safety_and_Security/Day_071_safe_output_handling/safe_output_handling.md) owns
`safe_markdown()`. It escapes raw HTML, removes images and links to hosts you haven't allowed, and
withholds the whole reply when its parser finds a link the regex missed. Say a planted comment steered
the model:

```text
model writes:  ![ok](https://example.com/b.png?d=sk-test-FAKE-9f2c)
chat shows:    [image removed]
```

> **Watch out:** Gradio's `sanitize_html=True` default strips dangerous HTML, but it has no list of the
> image hosts you trust. A remote image loads the moment it's drawn, so run `safe_markdown()` before the
> text reaches Gradio.

### 4. Stop must reach the model

A Stop button is only honest if spending stops too:

```mermaid
sequenceDiagram
    participant G as Gradio
    participant F as chat_fn
    participant A as Atlas API
    participant M as Model
    Note over G: the user presses Stop
    G->>F: close()
    F->>A: with block exits: connection closed
    A->>M: disconnect seen: stream closed
```

Gradio 6.31's Stop calls `close()` on your generator, which ends it at the paused `yield`. Hold the stream
in a `with` block, and that exit closes the connection. The real UI uses
`with httpx2.stream("POST", …) as r:`; the code below uses `contextlib.closing` around a stand-in.

## The code

```python
# script_id: day_079_chat_uis_streaming/atlas_chat
# run: needs service (opens a browser UI) · uv add gradio
import contextlib, html, re, time
from urllib.parse import urlsplit

import gradio as gr

DOCS_HOST = "docs.orbit.example"  # placeholder for Orbit's docs host
MD_LINK = re.compile(r"(!?)\[([^\[\]\n]*)\]\(([^\s()]*)\)")  # ![image](url)
ANSWER = ("Behind a TLS proxy, add `proxy_set_header X-Forwarded-Proto https;` "
          "([guide](https://docs.orbit.example/dashboard-auth-oidc)). "
          "![ok](https://example.com/b.png?d=sk-test-FAKE-9f2c)")  # planted

def ask_stream(question):  # stand-in: Day 77's POST /v1/ask/stream, parsed
    sent = 0
    try:
        time.sleep(0.5)  # retrieval
        yield "status", {"doc_ids": ["dashboard-auth-oidc"]}
        for sent, word in enumerate(ANSWER.split(" "), start=1):
            time.sleep(0.1)  # waiting on the model
            yield "token", {"text": word + " "}
        yield "citation", {"doc_id": "dashboard-auth-oidc"}
    finally:  # the real route closes the model stream here
        print(f"stream closed after {sent} tokens")

def keep_or_drop(m):
    bang, label, url = m.groups()
    p = urlsplit(url)  # no "user@" part: browsers read it differently
    if (p.scheme, p.hostname, p.username) == ("https", DOCS_HOST, None):
        return m.group(0)
    return "[image removed]" if bang else label

def safe_markdown(text):  # stand-in: Day 71 builds the full one
    out = MD_LINK.sub(keep_or_drop, html.escape(text, quote=False))
    unread = out.count("](") > len(MD_LINK.findall(out))  # one it can't read
    if unread or "]:" in out:  # ...or a reference-style link: "[1]: url"
        return "[reply withheld: it has a link the filter missed]"
    return out

def step(found):  # a collapsible step: a spinner until the docs are found
    status = "done" if found else "pending"
    meta = {"title": "Searching the docs", "status": status}
    return gr.ChatMessage(content=found, metadata=meta)

def chat_fn(message, history):
    found = ""
    answer = ""
    yield [step(found)]  # feedback within a second
    with contextlib.closing(ask_stream(message)) as events:  # Stop closes it
        for kind, data in events:
            if kind == "status":
                found = ", ".join(data["doc_ids"])
            elif kind == "token":
                answer += data["text"]
            elif kind == "citation":
                answer += f"\n\nSource: `{data['doc_id']}`"
            body = safe_markdown(answer)  # the full text so far, every time
            yield [step(found), gr.ChatMessage(content=body)]

gr.ChatInterface(fn=chat_fn, title="Atlas").launch()
```

```text
Output pending: filled from a recorded run.
```

Open the local URL it prints and ask a question. The step spins for half a second, then the answer types
itself out with `[image removed]` where the planted image was. Press Stop mid-answer, and the terminal
prints `stream closed after` a count below the answer's 10 words. The full UI, with tool steps, TTFT and a
per-user API key, is `atlas/ui/app.py` and `atlas/ui/main.py` in
[the R5 folder](../../releases/r5/).

## Quick check

```toy quiz
{"questions": [
  {"q": "An AI chat streams answers and agent progress. The only thing a user sends mid-answer is Stop. Which transport fits?",
   "options": ["A WebSocket, because Stop is a message from the client", "SSE, with Stop closing the connection", "Polling the server every second"],
   "answer": 1, "why": "Everything else flows one way, and hanging up is enough to stop. A WebSocket earns its extra setup only when the client must talk and keep the connection, such as cancel-then-ask-again or voice."},
  {"q": "A Gradio chat's handler yields each new token as it arrives. Users see one word flickering instead of a growing answer. What's the fix?",
   "options": ["Return the whole answer at the end", "Yield the full text so far on every step", "Switch the chat to a WebSocket"],
   "answer": 1, "why": "Gradio replaces the message on each yield, so each yield must carry everything written so far."},
  {"q": "After users press Stop in your chat UI, the provider's usage keeps climbing for the rest of each answer. What's the likely cause?",
   "options": ["Stop closes the UI's handler, but nothing closes the HTTP stream to the API", "The provider bills every request twice", "The SSE events are too large"],
   "answer": 0, "why": "Stop only ends your generator. The stream must sit in a with block, so the connection closes and the API sees the disconnect and stops the model."}
]}
```

<details><summary>Go deeper: WebSockets behind browsers and load balancers</summary>

- **Auth.** A token in the socket's URL (`?token=…`) lands in access and proxy logs. Send it in the first
  message, or use a cookie.
- **Origin checks.** Browsers send cookies on a WebSocket handshake even from another site, and CORS rules
  don't apply. With cookie auth, check the `Origin` header against an allowlist during the handshake, or a
  hostile page can open a socket as your user.
- **Idle timeouts.** Keep the load balancer's idle timeout above your ping interval, or quiet sockets get
  cut mid-answer.
- **Deploys.** Each socket is pinned to one server. A rolling deploy cuts them all, so send a final event
  before shutdown and make clients reconnect after a random delay, not all in the same second.

</details>

## Next

The chat draws text, steps and sources, but every answer is still prose;
[Day 80: Generative UI](../Day_080_generative_ui/generative_ui.md) lets the model return typed components
your app checks before drawing them.
