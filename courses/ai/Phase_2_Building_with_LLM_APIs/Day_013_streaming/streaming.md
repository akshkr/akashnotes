# Streaming Responses

Ask Atlas how a 40-minute job survives a 300-second lease, and the terminal stays blank. About 5 seconds
later (illustrative), the whole answer lands at once. The model had its first words ready long before that,
but the blocking call held them back until the last one was done.

## The big picture

```mermaid
flowchart TD
    R["One request with stream=True"] -->|"the API sends"| E["Events, one at a time"]
    E -->|"many text deltas"| S["Screen: words appear as they're made"]
    E -->|"one final event"| F["Full response: status and usage"]
```

A model writes its answer one token at a time, front to back, so the start exists long before the end.
Streaming sends it in pieces. Each piece is a **stream event**, a small typed message, and the text comes
in **deltas**: only the new piece of text, never the whole answer so far. The number users feel is the
**time to first token (TTFT)**: seconds from sending the request to the first delta.

> **Coming from Software Engineering?** A stream is `tail -f` on a log: typed records arrive one by one,
> and your loop folds them into one final value.

## How it works

### 1. Read a stream by hand

Here is a short answer about leases, trimmed to five events and the fields that matter (a real stream adds
a few setup events, ids and indexes). Fold the deltas into text in your head:

| # | Event `type` | What it carries | Text so far |
|---|---|---|---|
| 0 | `response.created` | an id; no text | |
| 1 | `response.output_text.delta` | `"Leases"` | `Leases` |
| 2 | `response.output_text.delta` | `" expire"` | `Leases expire` |
| 3 | `response.output_text.delta` | `" without heartbeats."` | `Leases expire without heartbeats.` |
| 4 | `response.completed` | the finished response, with usage | |

Every stream has this shape: setup events, many deltas, one final event. Each event also has a
`sequence_number` that counts up from 0.

### 2. Handle the events that matter

The SDK (OpenAI Python 3.46) defines over 50 event types, for tools, audio and reasoning too. For text,
your loop switches on `ev.type` and needs five of them:

| Event `type` | What to read | Means |
|---|---|---|
| `response.output_text.delta` | `ev.delta` | new text: append it and show it |
| `response.completed` | `ev.response` | finished; has `.usage` and `.status` |
| `response.incomplete` | `ev.response.incomplete_details.reason` | cut short, e.g. `max_output_tokens` |
| `response.failed` | `ev.response.error` | the model run failed |
| `error` | `ev.code`, `ev.message` | the stream itself broke |

Ignore the rest. Events are typed objects, so read `ev.delta`, not `ev["delta"]`.

### 3. Measure TTFT and total time

```mermaid
---
config:
  gantt:
    useWidth: 580
---
gantt
    title One 420-token answer (illustrative)
    dateFormat x
    axisFormat %-S s
    tickInterval 1second
    section Blocking
    Screen stays blank      :b1, 0, 4600
    Whole answer appears    :milestone, b2, 4600, 0ms
    section Streaming
    Wait (TTFT 0.4 s)       :s1, 0, 400
    Text scrolls in         :s2, 400, 4600
```

Both calls end at 4.6 seconds; streaming only moves the first word from 4.6 s to 0.4 s. Take three
readings with `time.perf_counter()`: before the request, at the first delta and at the final event.
**Tokens per second** is how fast text scrolls once it starts: output tokens ÷ (total − TTFT). Here that's
420 ÷ (4.6 − 0.4) = 100 tokens per second.

> **Watch out:** Hidden reasoning ([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md))
> runs before the first delta, so every second of it is TTFT that streaming can't hide. GPT-6 models
> default to `medium` effort; set `reasoning={"effort": "none"}` or `"low"` for chat replies.

### 4. Keep the full text and usage

Printing is half the job. You also need the text, to save in chat history, and the usage, to record cost
with [Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)'s
`cost_from_usage()`. Each comes from a different place:

| You need | Where it comes from |
|---|---|
| The text the user saw | every delta, appended to a list and joined at the end |
| Token counts, for cost and tokens per second | `ev.response.usage`, only on the final event |
| How it ended | `ev.response.status` on the final event, or nothing if you stopped first |

Deltas carry no token counts, so usage exists only if the final event arrives. The SDK's
`client.responses.stream()` helper does this bookkeeping, but its `get_final_response()` raises
`RuntimeError` when no `response.completed` event came.

### 5. Cancel cleanly

```mermaid
stateDiagram-v2
    state "Streaming deltas" as streaming
    state "completed: full text and usage" as completed
    state "incomplete or failed: status, usage if sent" as ended
    state "stopped early: partial text, no usage" as cancelled
    [*] --> streaming: request sent
    streaming --> completed: response.completed
    streaming --> ended: response.incomplete or failed
    streaming --> cancelled: Ctrl-C, deadline, dropped connection
```

A user who sees the answer going the wrong way presses Ctrl-C; a script stops after a deadline. Either
way, leave the loop inside a `with` block (`break` at a deadline, `except KeyboardInterrupt` for Ctrl-C):
leaving it closes the connection, and you keep the partial text. The SDK retries a failed request, but never a stream you're already reading. Whether the
server stops billing when you disconnect isn't documented (⚠ verify against current docs), so budget for
the full answer.

## When to use it

| Who waits on the output | Stream? | Why |
|---|---|---|
| A person, in a chat or a terminal | Yes | TTFT is the experience; total time is barely noticed |
| A batch job | No | Nobody is watching, and the SDK's retries cover a whole non-streamed call |
| Code that validates JSON as a whole ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)) | Usually no | Half a JSON object can't be validated |

## The code

```python
# script_id: day_013_streaming/stream_answer
# run: needs key · uv add "openai>=3.46,<4"
import os
import time

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
FACTS = ("Orbit facts: a worker holds a job's lease for lease_seconds "
         "(default 300). Every heartbeat_seconds (default 30) it renews "
         "the lease. If the lease expires, another worker can run the job.")
QUESTION = ("How does Orbit keep a 40-minute job alive on a 300-second "
            "lease? Answer in about 300 words.")
MAX_SECONDS = 30.0  # try 2.0 to see a clean cancel
END_EVENTS = {"response.completed", "response.incomplete",
              "response.failed"}

client = OpenAI()
parts = []    # every delta, in order: the text the user saw
final = None  # the finished response, with usage
ttft = None
t0 = time.perf_counter()
with client.responses.create(
        model=MODEL, instructions=FACTS, input=QUESTION,
        reasoning={"effort": "none"}, stream=True) as stream:
    for ev in stream:
        if ev.type == "response.output_text.delta":
            if ttft is None:
                ttft = time.perf_counter() - t0
            parts.append(ev.delta)
            print(ev.delta, end="", flush=True)  # show each piece now
            if time.perf_counter() - t0 > MAX_SECONDS:
                break  # leaving the with-block closes the connection
        elif ev.type in END_EVENTS:
            final = ev.response
        elif ev.type == "error":
            print(f"\nstream error: {ev.message}")
total = time.perf_counter() - t0
usage = final.usage if final else None  # only the final event has it

if ttft is not None:
    print(f"\n\nTTFT {ttft:.2f} s · total {total:.2f} s")
if usage is None:
    print(f"stopped early: kept {len(''.join(parts))} characters, no usage")
else:
    out = usage.output_tokens
    print(f"{final.status}: {out} output tokens,",
          f"{out / (total - (ttft or 0)):.0f} tokens/s")
```

```text
Output pending: filled from a recorded run.
```

Look for the answer scrolling in, then a TTFT well under a second against a total of several seconds.
Set `MAX_SECONDS = 2.0` and run it again: the text stops mid-sentence, and the last line says there's no
usage.

Cost: about $0.0002 on gpt-6-luna, roughly 100 tokens in at $0.10 per 1M and 400 out at $0.50 per 1M
(prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "You switch a chat app's model calls to streaming. Total time per answer stays about 5 seconds. Did the change work?",
   "options": ["No: streaming should make the whole answer faster", "Yes, if the first words now appear in under a second", "Only if the answer now costs fewer tokens"],
   "answer": 1, "why": "Streaming doesn't speed up generation. It moves the first word forward, and time to first token is the wait users feel."},
  {"q": "A streamed chat reply shows its first word after 3 seconds, though the reply itself scrolls fast. What's the likely cause?",
   "options": ["The model reasons at medium effort before writing", "The deltas are too large", "The stream was opened without a with-block"],
   "answer": 0, "why": "Hidden reasoning happens before the first text delta, so it all lands in time to first token. Set a low effort for chat replies."},
  {"q": "Your code stops reading a model stream after 2 seconds because the user cancelled. What do you still have?",
   "options": ["The partial text and the token usage", "The partial text only", "Nothing: a cancelled stream is lost"],
   "answer": 1, "why": "Usage arrives only on the final event, which never comes when you stop early. Keep the deltas you collected; they're what the user saw."}
]}
```

<details><summary>Go deeper: what a stream looks like on the wire</summary>

Under the SDK, a streamed response is one long HTTP response with the content type `text/event-stream`:
**Server-Sent Events (SSE)**, from [primer A5](../../Appendix_Primers/A05_http_json_apis.md). The server
keeps the connection open and writes each event as a few `field: value` lines, then a blank line:

```text
event: response.output_text.delta
data: {"type": "response.output_text.delta", "sequence_number": 1, "delta": "Leases"}

event: response.output_text.delta
data: {"type": "response.output_text.delta", "sequence_number": 2, "delta": " expire"}
```

The SDK reads these lines, parses the JSON and builds the typed events you loop over. Two things follow
from the format. A proxy that buffers responses can turn a smooth stream into one burst at the end. And
SSE flows one way, so "stop generating" can only be said by closing the connection. Serving this same
format from your own API is [Day 77](../../Phase_9_Production/Day_077_fastapi_serving/fastapi_serving.md);
showing it in a browser chat is [Day 79](../../Phase_9_Production/Day_079_chat_uis_streaming/chat_uis_streaming.md).

</details>

## Next

Atlas can now stream text back, but it can only read text in. A screenshot of a stack trace or a PDF of
the docs needs [Day 14: Multimodal Inputs: Images, Files & Audio](../../Phase_2_Building_with_LLM_APIs/Day_014_multimodal_inputs/multimodal_inputs.md).
