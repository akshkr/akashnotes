# Tracing & Observability in Depth

One triage of Orbit issue #22 makes three model calls, and nothing says which one is slow. [Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)'s log has a line for each call, but not which step each one served or what ran in between.

## The big picture

```mermaid
flowchart TD
    T["triage #22: the whole request, 4.1 s"] -->|"0.8 s"| C["classify: model call"]
    T -->|"0.04 s"| S["search_docs: retrieval"]
    T -->|"2.4 s"| D["draft: model call"]
    T -->|"0.8 s"| K["check: model call"]
```

A **trace** is an itemised receipt for one request. Each line on it is a **span**: one timed step with a name, a start, an end and a parent. Spans carry **attributes**, key-value pairs such as the model, the token counts and the dollars. Nesting turns the list into a tree, so you can see that `draft` sits inside `triage`, and that it took most of the time.

> **Coming from Software Engineering?** This is distributed tracing, as in Jaeger or Datadog APM (tools that time each hop of a request across services). It even uses the same open standard; what's new is that spans carry tokens and dollars.

## How it works

### 1. Itemise one request by hand

Here is the receipt for #22, run through [Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md)'s triage workflow, with the doc search from its step 3 added (illustrative numbers):

| Span | Inside | Time | Tokens in / out | Dollars |
|---|---|---|---|---|
| `triage` | (root) | 4,100 ms | | 0.00045 in all |
| `classify` | `triage` | 800 ms | 350 / 40 | 0.000055 |
| `search_docs` | `triage` | 40 ms | | |
| `draft` | `triage` | 2,400 ms | 1,600 / 300 | 0.00031 |
| `check` | `triage` | 800 ms | 700 / 30 | 0.000085 |

At $0.10 per 1M input and $0.50 per 1M output tokens (gpt-6-luna, as of 2026-11, verify), `draft` costs 1,600 × 0.10 / 1M + 300 × 0.50 / 1M = $0.00016 + $0.00015 = $0.00031. That's 69% of the bill and 59% of the time. Search, at 40 ms, isn't the problem. The 60 ms that no child covers is your own code between the calls.

### 2. Record spans with OpenTelemetry

**OpenTelemetry** (OTel) is the open standard and SDK for making spans. Here is the `draft` span, simplified (ids shortened):

```json
{"name": "draft",
 "trace_id": "4bf92f…",
 "span_id": "00f067…",
 "parent_id": "a3ce92… (triage)",
 "duration_ms": 2400,
 "status": "OK",
 "attributes": {"gen_ai.request.model": "gpt-6-luna",
                "gen_ai.usage.input_tokens": 1600,
                "gen_ai.usage.output_tokens": 300,
                "atlas.cost_usd": 0.00031}}
```

Every span in one request shares its `trace_id`; the `parent_id` makes the tree. A new span takes as its parent whichever span is **current**: open in a `with tracer.start_as_current_span(...)` block. Work handed to a thread pool starts with no current span, so it shows up as a separate one-span trace.

### 3. Let Phoenix add the model calls

**Phoenix** is a tracing app that runs on your laptop: `phoenix serve` puts its UI and its span intake on `http://localhost:6006`. Its `register(auto_instrument=True)` loads **OpenInference**, which patches the OpenAI SDK so each `responses.create` makes a span named `Response`, nested under your `draft`. Call `register()` before you create the client.

```mermaid
flowchart TD
    A["Your code: triage, classify, draft"] -->|"your spans"| S["OTel SDK, in your process"]
    O["OpenInference, patched into the OpenAI SDK"] -->|"one Response span per call"| S
    S -->|"over HTTP"| P["Phoenix on localhost:6006"]
    P --> U["One tree per request, in your browser"]
```

The two layers name the same facts differently. OTel's standard names for AI calls, the GenAI conventions, start with `gen_ai.`:

| What | OTel GenAI names (your spans) | OpenInference names (`Response` spans) |
|---|---|---|
| Kind of step | `gen_ai.operation.name`: `chat` | `openinference.span.kind`: `LLM` |
| Model | `gen_ai.request.model` | `llm.model_name` |
| Tokens | `gen_ai.usage.input_tokens`, `.output_tokens` | `llm.token_count.prompt`, `.completion` |
| Dollars | none defined | `llm.cost.total`, left empty by the OpenAI patch |

The GenAI names are still marked Development, OTel's label for "not stable yet". OTel's own patch for the OpenAI SDK doesn't trace the Responses API yet (as of 2026-11), so Phoenix's layer does that job. Neither fills in dollars, so Atlas adds `atlas.cost_usd` itself. Your spans are standard OTel, so moving them to another tracing backend means changing where they're sent, not the code that makes them.

> **Watch out:** OpenInference records prompts and answers by default, and Atlas's prompts can hold users' data. For real traffic, set `OPENINFERENCE_HIDE_INPUTS=true` and `OPENINFERENCE_HIDE_OUTPUTS=true`; [Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md) covers what to keep and for how long.

### 4. Turn spans into numbers

One receipt shows one request. To decide what to fix, read many. **p50** is the median: half the requests are faster. **p95** is the time 95% of requests beat: what your unlucky users wait. Over 20 triage runs (illustrative):

| Span | Spans seen | p50 | p95 | Dollars per request |
|---|---|---|---|---|
| `triage` | 20 | 4.1 s | 7.4 s | 0.00049 |
| `classify` | 20 | 0.8 s | 1.0 s | 0.000055 |
| `draft` | 22 | 2.4 s | 2.9 s | 0.00034 |
| `check` | 22 | 0.8 s | 0.9 s | 0.000094 |

The mean, about 4.4 s, describes nobody: 18 runs took about 4 s, and two took about 7.5 s. `draft` and `check` have 22 spans for 20 requests, because two drafts failed the check and went round again. Those two runs are the p95.

### 5. Fix one hotspot, then measure again

`draft` is the biggest line, and about 1,250 of its 1,600 input tokens are the `leases-and-heartbeats` sections that `search_docs` returned. Send only the two sections that match, "What a lease is" and "Sizing the two settings", then rerun the same 20 issues (illustrative):

| Over the same 20 runs | Before | After |
|---|---|---|
| `draft` input tokens | 1,600 | 850 |
| Dollars per request | 0.00049 | 0.00041 |
| p50 · p95 | 4.1 s · 7.4 s | 3.9 s · 7.1 s |
| Drafts that pass the check first time | 18 of 20 | 18 of 20 |

```mermaid
flowchart TD
    B["Biggest line: draft"] --> C["Change one thing: send two sections"]
    C --> R["Rerun the same 20 issues"]
    R --> G{"Pass rate held?"}
    G -->|"yes"| K["Keep it"]
    G -->|"no"| U["Undo it: cheaper but worse"]
```

The cost fell by about a sixth, but the time barely moved, since writing 300 output tokens takes longer than reading the input. A cheaper run whose drafts fail the check more often is a regression, not a fix. The p95 is still the two second-round drafts, and that's the next line to fix.

## The code

Start Phoenix in a second terminal first (`uv run phoenix serve`); the script sends its spans there and also prints the tree.

```python
# script_id: day_042_tracing_observability/traced_triage
# run: needs service (Phoenix) · needs key · uv add "openai>=3.46,<4"
#   arize-phoenix arize-phoenix-otel openinference-instrumentation-openai
import os
from openai import OpenAI
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter)
from phoenix.otel import register

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
provider = register(project_name="atlas", auto_instrument=True,
                    endpoint="http://localhost:6006/v1/traces", verbose=False)
memory = InMemorySpanExporter()  # a local copy of each span, to print below
provider.add_span_processor(SimpleSpanProcessor(memory),
                            replace_default_processor=False)  # keep Phoenix
client = OpenAI()  # after register(), the order Phoenix's docs use
tracer = trace.get_tracer("atlas")

ISSUE = ("#22 Same job runs on two workers at once (video transcode). Our "
         "transcode_video jobs take 10–14 minutes. We also get ORB-1101 "
         "LeaseExpired warnings now and then.")
DOCS = ("If the deadline passes without an acknowledgement, the broker "
        "assumes the worker is gone and makes the job claimable again.")

def complete(step, instructions, text):  # one model call = one span
    with tracer.start_as_current_span(step, attributes={
            "openinference.span.kind": "LLM",  # the kind Phoenix shows
            "gen_ai.operation.name": "chat", "gen_ai.provider.name": "openai",
            "gen_ai.request.model": MODEL}) as span:
        r = client.responses.create(model=MODEL, instructions=instructions,
                                    input=text)
        used = r.usage
        cost = (used.input_tokens * 0.10 + used.output_tokens * 0.50) / 1e6
        span.set_attributes({"gen_ai.usage.input_tokens": used.input_tokens,
                             "gen_ai.usage.output_tokens": used.output_tokens,
                             "atlas.cost_usd": cost})  # gpt-6-luna prices
        return r.output_text

with tracer.start_as_current_span("triage", attributes={
        "openinference.span.kind": "CHAIN"}):
    kind = complete("classify", "Reply with one word: bug or question.", ISSUE)
    with tracer.start_as_current_span("search_docs", attributes={
            "openinference.span.kind": "RETRIEVER"}):
        docs = DOCS  # stand-in: Day 27 builds real search
    complete("draft", f"Draft a short first reply to this Orbit {kind}.",
             f"{ISSUE}\n\nFrom the docs: {docs}")

provider.force_flush()  # send every span now, before the script exits
spans = sorted(memory.get_finished_spans(), key=lambda s: s.start_time)
names = {s.context.span_id: s.name for s in spans}
for s in spans:
    parent = names[s.parent.span_id] if s.parent else "-"
    ms = (s.end_time - s.start_time) / 1e6
    cost = s.attributes.get("atlas.cost_usd", 0)
    print(f"{s.name:<12} in {parent:<9} {ms:6.0f} ms  ${cost:.6f}")
print("The same tree is at http://localhost:6006, project atlas.")
```

```text
Output pending: filled from a recorded run.
```

Look for six spans: `triage` at the root, then `classify`, `search_docs` and `draft` inside it, and a `Response` span inside each model step. Only `classify` and `draft` carry dollars; the others show $0.000000, and the `Response` spans hold each request's detail in Phoenix.

Cost: well under $0.01 on gpt-6-luna for the two calls (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "In an LLM app's traces, each request's root span and retrieval step form one tree, but its model call shows up as a separate one-span trace. What's the likely cause?",
   "options": ["The model call ran in a thread pool, where no parent span was current", "The tracing backend dropped the parent span", "The model call was traced by a different library than the retrieval step"],
   "answer": 0, "why": "A span takes whatever span is current as its parent. A thread-pool worker starts with none, so its span begins a new trace."},
  {"q": "Over 20 requests to an LLM app, the mean latency is 4.5 s, yet users say they sometimes wait about 7 s. Which number should you track?",
   "options": ["The mean, measured over more requests", "p50, the median", "p95, the time 95% of requests beat"],
   "answer": 2, "why": "The slow tail is what unlucky users feel. A mean blends it with fast requests; p95 shows it on its own."},
  {"q": "A trace shows an LLM app's draft step is 70% of the cost, mostly pasted context. You trim the context and the cost per request falls by 16%. What must you check before shipping?",
   "options": ["That the answers still pass your quality check as often as before", "That p50 latency fell too", "That each request still has the same number of spans"],
   "answer": 0, "why": "Cheaper but worse is a regression. Rerun the same cases and compare the quality score, not only the bill."}
]}
```

## Next

Traces don't say whether an answer was right; [Day 43: Building Eval Datasets: Golden, Synthetic & Production](../Day_043_eval_datasets/eval_datasets.md) collects the cases that do.
