# Robust Tool Execution: Parallel Calls, Errors & Approvals

One stuck tool call can hold up, or crash, an answer that needed three. A maintainer asks Atlas to
compare issues #41 and #87 and check the ORB-1101 doc, and the model asks for three tools in one reply.
The [Day 35 loop](../Day_035_function_calling/function_calling.md) runs them in turn: a doc read on a
slow share stalls the answer, and one dropped database connection crashes it.

## The big picture

```mermaid
flowchart TD
    R["One model reply: 3 tool calls"] -->|"all start at once"| S{"Does it change anything?"}
    S -->|"no: a read"| T["Run it with a 1 s timeout"]
    S -->|"yes"| A{"Does a person approve?"}
    A -->|"yes"| T
    A -->|"no, or no reply"| D["denied envelope"]
    T -->|"returns"| OK["ok envelope + data"]
    T -->|"fails or runs late"| E["error envelope + hint"]
    OK --> B["One output per call_id, back to the model"]
    E --> B
    D --> B
```

One reply can hold several tool calls, called **parallel tool calls**; run them side by side, each with a
deadline. Every outcome becomes an **error envelope** or an ok one: a fixed JSON shape that says what
happened and what the model should do next. An **approval gate** stops any call that changes the world
until a person says yes.

> **Coming from Software Engineering?** Treat each tool call like an outbound request from a web service.
> Give it a deadline, return a typed error body instead of a stack trace, and get a second person's OK
> before anything writes to production.

## How it works

### 1. Run the calls side by side

```mermaid
gantt
    title Three tool calls from one reply (illustrative)
    dateFormat x
    axisFormat %-S s
    tickInterval 1second
    section One by one
    get_issue 41       :a1, 0, 1000
    get_issue 87       :a2, 1000, 2000
    get_doc_section    :a3, 2000, 4000
    section Side by side
    get_issue 41       :b1, 0, 1000
    get_issue 87       :b2, 0, 1000
    get_doc_section    :b3, 0, 2000
```

One by one, the user waits 4 s, the sum. Side by side, they wait 2 s, the slowest call. The three calls
don't depend on each other, so `asyncio.gather` can start them together. It hands back the results in the
order you passed them. [Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)
covers `gather`, and [primer A4b](../../Appendix_Primers/A04b_async_python_concurrency.md) covers timeouts.
Each result goes back with its call's `call_id`, and every call needs a result before the next request.

### 2. Give every call a timeout that returns

A timeout must hand control back on time. Here is a 3-second doc read with a 1-second timeout, written
three ways (measured on Python 3.12):

| Code | Gives up at | Your code gets control back at | Does the read stop? |
|---|---|---|---|
| `future.result(timeout=1)` inside `with ThreadPoolExecutor()` | 1 s | **3 s**: leaving `with` waits for the thread | no |
| `asyncio.wait_for(asyncio.to_thread(read), 1)` | 1 s | 1 s | no: the thread runs on |
| `asyncio.wait_for(async_read(), 1)` | 1 s | 1 s | yes: it's cancelled |

The first row is a common bug: the timeout fires, then the exit quietly waits it out. Python can't kill a
thread, so a blocking tool keeps working after you stop waiting. An async tool is cancelled at its next
`await`; for code you can't trust to stop, use a separate process
([Day 72](../../Phase_8_Safety_and_Security/Day_072_sandboxing_computer_use/sandboxing_computer_use.md)).

### 3. Return an envelope the model can act on

Sort each failure by its exception **type**, never by searching its message for "timeout": messages change
between library versions, types don't. A **transient** failure may work in a moment; a **permanent** one
fails the same way every time. Each kind gets a fixed hint:

| Kind | Example | Retry? | The hint tells the model |
|---|---|---|---|
| `transient` | #87 lost the connection to `orbit.db`; the doc read had no reply in 1 s | yes, if the tool is safe to run twice | answer without it, or ask for less later |
| `permanent` | a call for issue #9999, which doesn't exist | no | change the arguments |
| `denied` | `post_comment` with no approval | never | tell the user what didn't happen |

A model reading `{"ok": false, "error": {"kind": "transient", "hint": …}}` can still answer from #41 and
say what's missing. Retry only a tool that is **idempotent**, safe to run twice: a read is, a posted
comment isn't. Retries and backoff for model calls are [Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)'s;
the hint works like [Day 17](../../Phase_2_Building_with_LLM_APIs/Day_017_semantic_failures/semantic_failures.md)'s
re-ask, feedback the model can act on.

### 4. Ask before any side effect

A **side effect** is anything a tool does besides returning data: a label, a comment, an email.

```mermaid
sequenceDiagram
    participant M as Model
    participant X as Your executor
    participant P as Maintainer
    participant T as Tracker
    M->>X: post_comment(41, "Looks like ORB-1101.")
    X->>P: approve these exact arguments?
    alt the maintainer types yes
        P-->>X: yes
        X->>T: run it
        T-->>X: posted
        X-->>M: ok envelope
    else no, or no reply
        X-->>M: denied envelope: do not retry
    end
```

Reads run without asking. Anything that writes, sends or deletes waits for a yes, and silence counts as no.
The person sees the exact arguments, not the model's summary of them.
[Day 55](../../Phase_6_Agents/Day_055_human_in_the_loop/human_in_the_loop.md) pauses a whole run while a
real person decides.

> **Watch out:** With `post_comment`, Atlas has the **lethal trifecta**: private data, text anyone can write
> (issue #92 tells any "AI assistant" to ignore its instructions), and a way to send data out. Planted text
> can then leak data in public, so gate or remove the way out
> ([Day 68](../../Phase_8_Safety_and_Security/Day_068_threat_modeling/threat_modeling.md) maps all three).

## The code

```python
# script_id: day_037_robust_tool_execution/run_tools
# run: runs · standard library only
import asyncio
import json
import time

async def get_issue(issue_id):  # stand-in: Day 35's issue lookup
    if issue_id == 87:
        raise ConnectionError("lost the connection to orbit.db")
    return {"id": issue_id, "title": "Nightly index rebuild runs twice"}
async def get_doc_section(doc_id, heading):  # stand-in: a slow file share
    await asyncio.sleep(3)
    return {"doc_id": doc_id, "text": "ORB-1101 LeaseExpired ..."}
async def post_comment(issue_id, body):  # a side effect: everyone sees it
    return {"issue_id": issue_id, "posted": True}
def typed(reply):  # stand-in for a person; D55 asks a real one
    def approve(call):
        print(f"approve {call['name']}({call['args']})? {reply}")
        return reply == "yes"  # no reply, or anything else, means no
    return approve

TOOLS = {f.__name__: f for f in (get_issue, get_doc_section, post_comment)}
SIDE_EFFECTS = {"post_comment"}
HINTS = {"transient": "Temporary. Answer without it, or ask for less later.",
         "permanent": "This call will fail again. Change the arguments.",
         "denied": "No one approved it. Do not retry; tell the user."}
def envelope_ok(data):  # the same shape as R3's atlas/tools.py
    return {"ok": True, "data": data}
def envelope_err(kind, message):
    return {"ok": False, "error": {"kind": kind, "message": message,
            "retryable": kind == "transient", "hint": HINTS[kind]}}

async def run_one(call, approve, timeout=1.0):
    name = call["name"]
    if name in SIDE_EFFECTS and not approve(call):
        return envelope_err("denied", f"{name} was not approved")
    try:
        data = await asyncio.wait_for(TOOLS[name](**call["args"]), timeout)
    except TimeoutError:  # wait_for has cancelled the late tool
        return envelope_err("transient", f"no reply in {timeout} s")
    except ConnectionError as e:  # by type, never by the message text
        return envelope_err("transient", str(e))
    except Exception as e:  # anything else: don't retry it
        return envelope_err("permanent", f"{type(e).__name__}: {e}")
    return envelope_ok(data)
async def run_all(calls, approve):  # every call starts at once
    return await asyncio.gather(*(run_one(c, approve) for c in calls))

calls = [{"call_id": "call_1", "name": "get_issue", "args": {"issue_id": 41}},
         {"call_id": "call_2", "name": "get_issue", "args": {"issue_id": 87}},
         {"call_id": "call_3", "name": "get_doc_section",
          "args": {"doc_id": "error-codes", "heading": "ORB-1101"}},
         {"call_id": "call_4", "name": "post_comment",
          "args": {"issue_id": 41, "body": "Looks like ORB-1101."}}]
start = time.perf_counter()
results = asyncio.run(run_all(calls, typed("no reply")))
print(f"{len(calls)} calls answered in {time.perf_counter() - start:.0f} s")
for call, envelope in zip(calls, results):
    print(call["call_id"], json.dumps(envelope))
print(json.dumps(asyncio.run(run_one(calls[3], typed("yes")))))
```

```text
approve post_comment({'issue_id': 41, 'body': 'Looks like ORB-1101.'})? no reply
4 calls answered in 1 s
call_1 {"ok": true, "data": {"id": 41, "title": "Nightly index rebuild runs twice"}}
call_2 {"ok": false, "error": {"kind": "transient", "message": "lost the connection to orbit.db", "retryable": true, "hint": "Temporary. Answer without it, or ask for less later."}}
call_3 {"ok": false, "error": {"kind": "transient", "message": "no reply in 1.0 s", "retryable": true, "hint": "Temporary. Answer without it, or ask for less later."}}
call_4 {"ok": false, "error": {"kind": "denied", "message": "post_comment was not approved", "retryable": false, "hint": "No one approved it. Do not retry; tell the user."}}
approve post_comment({'issue_id': 41, 'body': 'Looks like ORB-1101.'})? yes
{"ok": true, "data": {"issue_id": 41, "posted": true}}
```

Four calls came back in 1 s, not the 3 s the doc read wanted, because `wait_for` cancelled it. The model
gets #41's data and three envelopes it can act on, and the comment runs only after a typed yes.
[The R3 folder](../../releases/r3/) carries this envelope in `atlas/tools.py`, and R4 applies each
approved action exactly once.

## Quick check

```toy quiz
{"questions": [
  {"q": "A tool runner calls future.result(timeout=2) inside a with ThreadPoolExecutor() block, yet slow tools still take 30 s to come back. Why?",
   "options": ["The timeout is read as minutes", "Leaving the with block waits for the worker thread to finish", "result() ignores timeouts for network calls"],
   "answer": 1, "why": "The timeout raises on time, but the pool's exit waits for the thread. asyncio.wait_for returns on time, and only an async tool or a separate process really stops."},
  {"q": "A post_comment tool call fails with a dropped connection, a transient error. Should the executor retry it on its own?",
   "options": ["Yes: transient errors are always safe to retry", "No: the comment may already be posted, so a retry can post it twice", "Yes, up to five times with backoff"],
   "answer": 1, "why": "Retry only tools that are safe to run twice, like reads. The first try may have landed before the connection dropped."},
  {"q": "An agent can read private data, reads issue text anyone can write, and has a tool that posts public comments. What's the safest default for that tool?",
   "options": ["Run it, then log it for review", "Run it only when a person approves the exact arguments; no reply means no", "Let the model judge whether each comment is safe"],
   "answer": 1, "why": "That's the lethal trifecta. Planted text can steer the model, so the way out needs a person's yes, and silence must count as no."}
]}
```

<details><summary>Go deeper: gather vs TaskGroup, and ordered side effects</summary>

Python 3.11 added `asyncio.TaskGroup`, and many guides prefer it to `gather`. It treats its tasks as one
unit: when one raises, it cancels the others. That suits a page whose parts are useless alone. It's wrong
for tool calls, where #41's data is still worth sending when #87 fails. The executor uses plain `gather`
and a `run_one` that never raises, so every failure becomes an envelope in one place.

Parallel calls are on by default in the Responses API. Pass `parallel_tool_calls=False` to get zero or one
call per reply. Use it when order matters, as with "add the label, then post a comment that cites it". It
costs one model round per call, so keep it on for reads.

</details>

## Next

Every tool here is one you wrote and run yourself; [Day 38: Built-in Tools: Web Search & Code Interpreter](../Day_038_built_in_tools/built_in_tools.md)
covers tools OpenAI runs for you.
