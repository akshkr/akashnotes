# Async Jobs & Long-Running Work

Triaging all 47 open Orbit issues takes minutes; the proxy hangs up at 60 seconds. The maintainer hits
refresh, a second report starts, and you pay for both runs while nobody reads either.

## The big picture

```mermaid
flowchart TD
    C["Client"] -->|"1. submit the work"| A["Atlas API"]
    A -->|"2. a job ID, at once"| C
    A -->|"enqueue"| Q["Queue"]
    Q -->|"next job"| W["Worker process"]
    W -->|"status and result"| S["Job record"]
    C -->|"3. poll with the ID"| A
    A -->|"read"| S
```

Work that outlives a request becomes a **job**: a unit of work with an ID, stored where any process can find it.
The request only hands the work over and returns the ID. A **worker**, a separate process, does the slow part.
The client **polls**: it asks "done yet?" with the ID until the answer is yes.

> **Coming from Software Engineering?** This is the Celery or Sidekiq pattern: accept, return `202` and an
> ID, run it on a worker. Background mode is the same pattern with OpenAI running the queue.

## How it works

### 1. Hand out a ticket

A dry cleaner gives you a numbered ticket, not a chair to wait in. Here is that triage report both ways
(times illustrative):

| Time | Held connection | Ticket |
|---|---|---|
| 0 s | `POST`, waiting | `POST` → `202 Accepted`, ticket `report-7f3a` |
| 60 s | proxy timeout; the user retries, run 2 starts | `GET` → running, 12 of 47 |
| 360 s | run 1 finishes; nobody is listening | `GET` → succeeded, report attached |
| Cost | 2 reports | 1 report |

The ticket is all the client needs, and losing the connection loses nothing.

### 2. Background mode: OpenAI holds the job

When the slow part is one model call, such as a high-effort investigation of issue #213, send
`background=True`. The call returns at once with status `queued`, and the response ID is your ticket for
`client.responses.retrieve(id)`.

```mermaid
stateDiagram-v2
    [*] --> queued: create(background=True)
    queued --> in_progress
    in_progress --> completed
    in_progress --> failed
    in_progress --> incomplete: hit a limit
    queued --> cancelled: cancel
    in_progress --> cancelled: cancel
```

Keep polling while the status is `queued` or `in_progress`; the other four are final. If you give up, call
`responses.cancel(id)`, or the run keeps going on your bill. It doesn't need `store=True`: with
`store=False` the response is still kept about 10 minutes for polling, so poll promptly
([Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md) owns retention).

> **Watch out:** A polling loop with no sleep sends hundreds of requests a minute, and the job finishes no
> sooner. Wait 2 seconds between polls at first, and back off toward 10.

### 3. Your own queue: Redis and RQ

The triage report is 47 model calls plus your own bookkeeping, so it needs your own queue. **Redis** is an
in-memory key–value server that every API process and worker can reach; run it with compose
([A08](../../Appendix_Primers/A08_docker_compose.md)). Four commands cover what Atlas does with it:

| Command | What it does | Atlas uses it for |
|---|---|---|
| `SET k v NX EX 86400` | set only if absent, expire in a day | the idempotency gate (step 5) |
| `HSET k field v` | a small record of fields | each issue's triage result |
| `SADD k 16` / `SISMEMBER k 16` | add to a set / test membership | issues already done |
| `EXPIRE k 86400` | delete the key later | stop dead jobs filling memory |

**RQ** (Redis Queue) stores a function's import path and arguments in Redis; `rq worker atlas-reports
--with-scheduler` imports the function and runs it, retries included.

### 4. Submit, then poll

The API turns the queue into two routes on the [Day 77](../Day_077_fastapi_serving/fastapi_serving.md) app:

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Atlas API
    participant R as Redis
    C->>A: POST /v1/reports
    A->>R: enqueue job report-7f3a
    A-->>C: 202, Location /v1/reports/report-7f3a
    C->>A: GET /v1/reports/report-7f3a
    A->>R: read status and progress
    A-->>C: running, 30 of 47, Retry-After 5
    C->>A: GET /v1/reports/report-7f3a
    A-->>C: succeeded, with the report
```

`Retry-After` tells a polite client how long to wait. An unknown or expired ID gets `404`.

### 5. Make it safe to retry

The client sends an `Idempotency-Key` header, the same on every retry. One atomic `SET ... NX` claims it,
so no second request can slip in between a check and an enqueue:

| Request | `SET idem:monday-report report-7f3a NX` | Result |
|---|---|---|
| First `POST` | `OK`: the key was free | enqueue `report-7f3a` |
| Retry after refresh | `nil`: the key exists | return `report-7f3a`; no new job, no new bill |

The job is **resumable** too: it adds each finished issue to a done set and skips it on a re-run. A worker
killed after 5 issues leaves 42 to triage when RQ retries, not 47. Side effects such as posting labels
need their own keys ([Day 54](../../Phase_6_Agents/Day_054_langgraph_durability/langgraph_durability.md)).

## When to use it

| The work | Use | Why |
|---|---|---|
| A user waits on screen, under a minute | Streaming ([Day 77](../Day_077_fastapi_serving/fastapi_serving.md)) | No job needed; background mode's first token comes later |
| One model call that may take minutes | Background mode | OpenAI holds the job; you store one ID |
| Many steps of your own (loops, DB writes) | Your queue: Redis and RQ | You own retries, progress and resume |
| Thousands of independent calls, by tomorrow | Batch ([Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md)) | 50% of the price, a 24-hour window, up to 50,000 requests per file |

Instead of polling, OpenAI can post a `response.completed` webhook to your URL; check its signature with
`client.webhooks.unwrap(raw_body, headers)`, which reads `OPENAI_WEBHOOK_SECRET`.

## The code

```python
# script_id: day_078_async_jobs/background_poll
# run: needs key · uv add openai
import os
import time

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
FINAL = {"completed", "failed", "cancelled", "incomplete"}

# stand-in: issue 213 typed in; R4 (Day 76) reads the real tracker
ISSUE = ("Worker memory grows steadily since 3.2.0 until ORB-2101 "
         "WorkerOOM (prefetch = 500). On 3.1.2 RSS was flat at ~400 MB.")


def wait_for(client, response_id, timeout_s=900):
    """Poll with backoff: 2 s at first, then up to 10 s."""
    start = time.monotonic()
    delay = 2.0
    last = None
    while True:
        resp = client.responses.retrieve(response_id)
        elapsed = time.monotonic() - start
        if resp.status != last:
            print(f"{elapsed:5.0f}s  {resp.status}")
            last = resp.status
        if resp.status in FINAL:
            return resp
        if elapsed > timeout_s:
            client.responses.cancel(response_id)  # we gave up: stop the run
            raise TimeoutError(f"{response_id} still {resp.status}")
        time.sleep(delay)
        delay = min(delay * 1.5, 10.0)


client = OpenAI()
job = client.responses.create(
    model=MODEL,
    background=True,  # returns at once, status "queued"
    reasoning={"effort": "high"},
    input="Investigate this Orbit issue. List the likely causes and "
          "what to check first.\n\n" + ISSUE,
)
print("ticket:", job.id)  # store this; any process can poll it
report = wait_for(client, job.id)
print(report.output_text[:300])
```

```text
Output pending: filled from a recorded run.
```

What to look for: a ticket ID, then one line per status change (usually `queued`, `in_progress`,
`completed`), stamped with the seconds since the first poll. The queue side (`enqueue_report()` with its
`SET NX` gate, and the resumable `build_triage_report()`) is `atlas/jobs.py` in
[the R5 folder](../../releases/r5/).

Cost: about $0.01 on gpt-6-luna at high effort, illustrative until recorded (prices as of 2026-11; verify
at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A report request times out, the user refreshes, and the logs show two identical report jobs, both billed. What stops a retry from starting a second job?",
   "options": ["A longer proxy timeout", "An idempotency key the client resends, claimed with one atomic set-if-absent", "Polling the job more often"],
   "answer": 1, "why": "The same key maps to the same job, so a retry returns the first job's ID instead of starting and billing a second one."},
  {"q": "A script polls an OpenAI background-mode response in a loop with no sleep. What happens?",
   "options": ["The job finishes sooner", "Hundreds of wasted requests a minute, and the job takes just as long", "OpenAI cancels the job"],
   "answer": 1, "why": "Polling only reads the status; it can't speed the work. Wait 2 seconds at first and back off toward 10."},
  {"q": "You need summaries of 5,000 independent documents by tomorrow, at the lowest price. Which fits best?",
   "options": ["Background mode", "Your own Redis queue", "The Batch API"],
   "answer": 2, "why": "Batch costs 50% of the standard price and returns within a 24-hour window, which suits work nobody waits on."}
]}
```

## Next

Polling tells a script when the work is done, but a chat screen should show progress as it happens:
[Day 79: Chat UIs & Streaming Transports](../Day_079_chat_uis_streaming/chat_uis_streaming.md).
