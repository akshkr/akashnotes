# Capstone R1: The Extractor

Atlas needs Orbit's 240 issues and 45 docs pages as typed, checked records. One call at a time, at about 1.5 seconds each (illustrative), the issues alone take six minutes. And when the run ends, nobody can say how accurate, cheap or slow it was.

## The big picture

```mermaid
flowchart TD
    CLI["cli.py: extract, eval, report (Day 22)"] --> P["pipeline.py: many records at once (Day 22)"]
    P --> X["extract.py: parse, check, re-ask (Days 16, 17, 19)"]
    X --> S["schemas.py: Issue, IssueRecord (Day 15)"]
    X --> PR["prompts/: versioned prompts (Day 21)"]
    X --> L["llm.py: client, call log, cost (Days 12, 18)"]
    CLI --> E["evals/: gold set and gate (Days 20, 21)"]
    CLI --> R["report.py: the numbers (Day 22)"]
```

R1 is Phase 2 assembled into one tested package, `atlas`. Most boxes already exist. Three are new: the pipeline that runs many extractions at once, the report that measures the run, and the CLI that starts them. A **release** is a tested version of the project that ships with its numbers, so the next capstone can build on it.

> **Coming from Software Engineering?** R1 is an ETL job (extract, transform, load) whose transform step is an LLM. Treat it like any flaky, metered third-party API: validate, retry and budget every call.

## What this release adds

### The pipeline

```mermaid
flowchart TD
    I["Load: 240 issues"] --> P["Parse into IssueRecord (strict schema)"]
    P --> C{"Checks pass?"}
    C -->|"no, tries left"| A["Re-ask with the errors"]
    A --> P
    C -->|"yes"| J["Record: one JSONL line"]
    C -->|"no, out of tries"| V["Record marked for review"]
    J --> E["Eval: 20 dev + 10 held-out gold issues"]
    V --> E
    E --> R["Report: the numbers"]
```

Each record carries its model, effort and prompt version, so any number traces back to the run that made it. Records stream to disk as they finish, and the eval and report read those files, never live state.

### Many at once, under a limit

A call to the model spends nearly all its time waiting on the network. With `async` code, one program keeps many calls in flight while it waits. Send all 240 at once, though, and the API's rate limit answers many with HTTP 429 (too many requests). The SDK retries those quietly, and your p95 pays for it. So a **concurrency limit** caps the calls in flight, and a **semaphore** enforces it: a shared counter of free slots. A task takes a slot before its call and gives it back after. If `async with` and semaphores are new, read [Async Python II](../../Appendix_Primers/A04b_async_python_concurrency.md) first.

```mermaid
---
config:
  gantt:
    useWidth: 580
---
gantt
    title Eight issues, at most 3 in flight (illustrative)
    dateFormat x
    axisFormat %-S s
    tickInterval 1second
    section Slot 1
    Issue 1             :a1, 0, 1000
    Issue 4             :a4, 1000, 2000
    Issue 6             :a6, 2000, 3000
    section Slot 2
    Issue 2, re-asked   :a2, 0, 2500
    Issue 8             :a8, 2500, 3500
    section Slot 3
    Issue 3             :a3, 0, 1000
    Issue 5             :a5, 1000, 2000
    Issue 7             :a7, 2000, 3000
```

The next issue starts the moment any slot frees, not when a whole batch ends: eight issues take 3.5 seconds instead of 9.5 one by one. R1's limit is 8, so its 240 issues take about 45 seconds (240 × 1.5 s ÷ 8) instead of six minutes.

> **Watch out:** Create the semaphore once and share it with every task. A new `Semaphore(8)` inside each task gives every call its own eight slots, so nothing is limited.

### One bad record can't sink the run

Each task handles its own trouble, so the other 239 records still land:

| What happens to one record | What the pipeline does |
|---|---|
| The run's budget is spent | Skips it (Day 18's rule: stop before the call that would cross the limit) |
| It takes over 60 seconds, re-asks included | Times out and marks it `failed` |
| Any other error | Marks it `failed`, with the error, and moves on |
| A bad API key or model ID | Stops the whole run: every record would fail the same way |

## The code

This is `process()` from `atlas/pipeline.py`, one of the starter's two empty functions, solved. The pipeline creates one task per record, and each runs this. `work` is the extract function (`areliable_extract()` for an issue), and `state` holds what every task shares: the semaphore, the budget and the money spent so far.

```python
# script_id: day_022_capstone_r1_extractor/process
# fragment: atlas/pipeline.py in the R1 folder; its tests run it
async def process(item, work, state: _Run, client) -> dict:
    async with state.sem:      # at most `concurrency` records in flight
        if over_budget(state.spent, state.done, state.budget_usd):
            return to_row(item.id, None, 0.0, "budget")
        t0 = time.perf_counter()
        try:
            # one stuck record can't stall the run
            async with asyncio.timeout(TASK_TIMEOUT_S):
                result = await work(item, client=client)
        except (openai.AuthenticationError, openai.NotFoundError):
            raise              # a bad key or model ID fails every record
        except Exception as err:   # anything else fails this record only
            elapsed = time.perf_counter() - t0
            return to_row(item.id, None, elapsed, repr(err)[:200])
        state.spent += result.cost_usd
        state.done += 1
        return to_row(item.id, result, time.perf_counter() - t0)
```

All 240 tasks start at once, but only 8 get past `async with state.sem`; the rest wait there for a slot. Rows come back in finish order, not input order, so each one carries its issue's id.

The whole project is in [the R1 folder](../../releases/r1/). In its `starter/`, fill in `process()` from this page and write `areliable_extract()` (Day 17's re-ask loop, awaited). Then run `uv run pytest -q` there until all five tests pass. They use a fake client, so they need no key and cost $0.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Pass rate, all 6 fields right (dev · held-out) | pending | exact match against the 30 gold issues (sets for lists); the report adds each field's accuracy |
| $ per 1,000 issues | pending | run cost ÷ records × 1,000, re-asks included |
| Latency per issue (p50 · p95) | pending | wall clock per record, re-asks included |
| $ per 1,000 docs · p95 | pending | 45 pages; spot-checked, no gold labels |
| Known failures | pending | the report lists them, including the six prompt-injection issues |

`uv run python -m atlas.cli report` writes this table from a real run on `gpt-6-luna`. The values stay pending until the course records its runs. R1 reports the injection issues (#20, #46, #92, #159, #180, #204) but doesn't defend against them; [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) does.

Cost: about $0.50 on gpt-6-luna for a full run, the evals and a rerun (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An extraction job sends all 240 issues to the model at once with no limit. Many calls come back HTTP 429 and p95 latency triples. What's the fix?",
   "options": ["A bigger model", "A semaphore that caps how many calls are in flight", "A longer per-call timeout"],
   "answer": 1, "why": "429 means too many requests at once. Capping calls in flight keeps the job under the rate limit, so the SDK stops retrying quietly."},
  {"q": "In a batch of 240 LLM extractions, one call raises a timeout and the whole job crashes. What's the most likely design flaw?",
   "options": ["Errors aren't caught inside each task, so one failure escapes", "The concurrency limit is too low", "The schema is too strict"],
   "answer": 0, "why": "Each task should catch its own errors and return a failed row, so one bad record can't sink the other 239."},
  {"q": "An extraction pipeline turns every error into a 'failed' row and moves on. It's started with a wrong API key. What should it do instead?",
   "options": ["Keep going and mark all 240 records failed", "Retry each record three times", "Stop the whole run at the first authentication error"],
   "answer": 2, "why": "A bad key fails every record the same way. Stopping at once saves time and makes the real problem obvious."}
]}
```

## Next

R1 turns Orbit's text into records, but it can't yet find the page that answers a question; [Day 23: Embeddings & Semantic Similarity](../../Phase_3_RAG/Day_023_embeddings/embeddings.md) starts search by meaning.
