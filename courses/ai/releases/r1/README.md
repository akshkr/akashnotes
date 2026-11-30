# Atlas R1 · The Extractor

**Day 22.** R1 turns Orbit's 240 issues and 45 docs pages into typed, checked records. It runs many
extractions at once under a hard limit, re-asks when a record fails its checks, stops at a budget, and
reports its own numbers.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Pass rate, all 6 fields right (dev · held-out) | pending | exact match against the gold issues (sets for lists); per-field rows follow it |
| $/1k issues | pending | run cost ÷ records × 1,000, re-asks included |
| Latency per issue (p50 · p95) | pending | wall clock per record, re-asks included |
| $/1k docs · p95 | pending | 45 pages; spot-checked, no gold labels |
| Known failures | pending | `atlas report` lists them, including the six prompt-injection issues (#20, #46, #92, #159, #180, #204), which R1 reports but doesn't defend against (Day 69 does) |

`uv run python -m atlas.cli report` writes this table from a real run on `gpt-6-luna`, with throughput, cache
hit rate and retries too. The values stay *pending* here until the course records its runs.

## Run it

```bash
cd courses/ai/releases/r1/solution
uv run pytest -q                                    # 5 tests, fake client: no key, $0
export ORBIT_DATA=../../../datasets/orbit           # pytest sets this for you; the CLI needs it
export OPENAI_API_KEY=...                           # real runs only
uv run python -m atlas.cli extract issues           # then: extract docs · eval dev · eval heldout · report
```

## Build it yourself

`starter/` is the same project with two functions left empty. Its tests fail until you write them:

| File | Function | What it does |
|---|---|---|
| `atlas/pipeline.py` | `process()` | runs one record inside the semaphore: budget check, timeout, error → row |
| `atlas/extract.py` | `areliable_extract()` | parse → semantic checks → re-ask with the errors, bounded |

```bash
cd courses/ai/releases/r1/starter
uv run pytest -q                                    # red until both functions work
```

Stuck? Compare with `solution/`. Don't edit `starter/` in the repo: `python3 tools/releases.py starters`
regenerates it from `solution/` and `release.toml`.

## What's inside

| File | What it holds | Built on |
|---|---|---|
| `atlas/config.py` | every setting: model, effort, data path, concurrency, prices | Days 2, 12, 18, 21 |
| `atlas/llm.py` | the async client, the call log, cache-aware cost, p50/p95 | Days 12, 18 |
| `atlas/schemas.py` | `Issue`, `IssueRecord`, `DocPage`, `DocRecord`, the loaders | Day 15 |
| `atlas/extract.py` | strict parsing, semantic checks, the re-ask loop, docs → `DocRecord` | Days 16–17, 19 |
| `atlas/pipeline.py` | bounded async extraction, the budget stop, `RunSummary` | Day 22 |
| `atlas/prompts/` | versioned prompt files, their hashes and a lock | Day 21 |
| `atlas/evals/` | the checks, the eval report and the pass-rate gate | Days 20–21 |
| `atlas/report.py` | the numbers-first section of this README | Day 22 |
| `atlas/cli.py` | `extract` · `eval` · `report` | Day 22 |
| `tests/test_r1.py` | re-asks, one failure not sinking the run, the semaphore bound, the budget stop, doc records | Day 19's fake client |
