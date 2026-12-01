# Building Your Portfolio

A README that lists frameworks tells a reviewer what you used, not whether it works. Each Atlas release
measures something: R2 scores its search on 20 test queries, and R3 counts duplicate comments after a crash.
Put those numbers, and a demo, where a reviewer looks first.

## The big picture

```mermaid
flowchart TD
    R["R1–R5 release folders"] -->|"your recorded runs"| N["A numbers-first README per release"]
    N --> T["One Atlas repo, with a tour README on top"]
    W["One write-up: a decision and its numbers"] -->|"links to"| T
    T -->|"skims the top"| V["A reviewer"]
    V -->|"cold clone, uv run pytest -q"| C["Tests pass, no key needed"]
    V -->|"in the interview"| I["Where did each number come from?"]
```

A **numbers-first README** opens with what the project does and a table of measured results, each with how
it was measured. A **cold clone** is a fresh clone on a machine that has never run the project. A
**write-up** is one short post on one decision you made, with the numbers that settled it.

> **Coming from Software Engineering?** A numbers-first README is release notes with benchmarks, and the
> cold clone is the smoke test a new teammate runs on day one.

## How it works

### 1. Proof beats claims

Every claim on a portfolio needs a number behind it, and a file that produces the number.

| Claim | Proof a reviewer can check | Where |
|---|---|---|
| "Built a RAG assistant" | recall@5 for vector, hybrid and hybrid + rerank, on 20 test cases | [R2](../../releases/r2/) |
| "It's secure" | maintainer-only issues seen in 20 anonymous searches (the gate is 0) | R2 |
| "Agents that recover" | duplicate comments after a kill -9 mid-write and a resume | [R3](../../releases/r3/) |
| "Production-ready" | load-test p95 and the error budget left | [R5](../../releases/r5/) |

Recall@5 is the share of each query's right pages found in the top 5 results
([Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md)). The left column is
what a reviewer can't check; the middle column is what they can.

### 2. One system, five releases

You built one product five times over, each release on top of the last, so show it as one repo. The
[releases index](../../releases/README.md) is already the tour README's shape: one row per release, each
linking its own README.

| Release | What it proves | Its headline numbers |
|---|---|---|
| [R1](../../releases/r1/) | typed, checked records under a budget | pass rate with all 6 fields right; $ per 1k issues |
| R2 | cited answers, measured before and after each retrieval fix | recall@5 and MRR; ACL leaks |
| R3 | a durable agent, gated by trajectory evals | smoke-set success on 5 gold issues; crash-resume duplicates |
| [R4](../../releases/r4/) | triage of untrusted issues, acting once and only after approval | attack success rate; label F1 on 30 gold issues |
| R5 | R2–R4 behind one API, load-tested | load-test p95; error budget left |

Then write the one write-up. Pick a decision with a before and an after, such as R2's hybrid search and
reranker. Give the problem, what you measured, what changed, the result and what still fails, and link the
repo. A small project you split into its own repo gets the same numbers-first README. Pin the Atlas repo on
your GitHub profile, and share the write-up's link on LinkedIn.

### 3. Write the README numbers first

Each release README already has this order. Keep it in your copy, and fill the Value column from your own
recorded runs.

| Section | What a reviewer learns | R2's version |
|---|---|---|
| Purpose | what it does, in one paragraph | cited answers about Orbit, or "I don't know" |
| The numbers | what's measured, and on how many cases | recall@5, faithfulness, $ per answer, p95, ACL leaks, the demo |
| Known failures | that you know where it breaks | version mixing; the right answer cited from the wrong page |
| Run it | one command that works, then what needs a key | `uv run pytest -q`: 45 tests, no key |
| What's inside | which file holds what, and which day built it | `atlas/rag.py` holds `run_rag()`; Days 28, 29, 31 |

Name the setup beside each number: the model, the embedder, the backend, the reranker and the date.

> **Watch out:** Without a key, R3 runs a scripted model and its report still names `gpt-6-luna`. Numbers
> from R3's scripted model, R4's offline stand-ins or R5's stub backend test the plumbing, not quality, so
> never publish them.

### 4. Make it run from a cold clone

A reviewer who clones R2 should get green tests before they read any code. Walk it through on a fresh
machine yourself.

| Step | Command | Needs |
|---|---|---|
| Install | `uv sync` | nothing; the direct dependencies are pinned in `pyproject.toml` |
| Test | `uv run pytest -q` | nothing: a fake client, $0. The first run downloads one tiktoken file |
| Pin the rest | `uv lock`, then commit `uv.lock` | the course's `.gitignore` skips it, so delete that line; [Day 82](../../Phase_9_Production/Day_082_containerize_deploy/containerize_deploy.md)'s image build needs one |
| Real runs | `OPENAI_API_KEY`, `ATLAS_MODEL` and `ORBIT_DATA` in `.env`, then `uv run --env-file .env …` | the releases don't load `.env` the way [Day 2](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md)'s script does; it stays out of git |
| Demo | a recorded clip in the README | R2's share link lasts up to a week ([Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md)) |

Orbit's data is CC0 (public domain), so ship it in the repo at `datasets/orbit/`, beside `releases/`: each
release's tests look there when `ORBIT_DATA` isn't set. R5's keyless `stub` backend runs from a cold clone.
Its `reference` backend needs R2–R4's modules and Postgres, and R4's live run needs R3's investigator, so keep
those notes in their READMEs.

## One example

R2's real README is the model. Its top, as a short shape:

```text
# Atlas R2 · Ask
R2 answers questions about Orbit with sources, and says
"I don't know" when no claim is left.

| Number                               | Value   | How it's measured           |
|--------------------------------------|---------|-----------------------------|
| recall@5: vector → hybrid → + rerank | pending | 20 test cases; gate ≥ 0.80  |
| $ per answer                         | pending | 35 answer cases             |
| ACL leaks, anonymous                 | pending | 20 searches; gate = 0       |
| Demo                                 | pending | a 20-second recording       |
```

Every value stays pending until your own run. `uv run python -m scripts.run_evals` measures one setup and
exits 1 if a gate fails. The earlier values in the recall row come from the same script:
`ATLAS_RETRIEVAL=vector ATLAS_RERANKER=none` for vector only, and `ATLAS_RERANKER=none` for hybrid without the
reranker. So each number points at a command a reviewer could rerun, and you can say where it came from.

## Quick check

```toy quiz
{"questions": [
  {"q": "A portfolio README for a RAG assistant opens with: hybrid search, a reranker, pgvector, a Gradio UI. What change helps a reviewer most?",
   "options": ["Add more frameworks so it looks complete", "Open with what it does and a table of measured results, each with how it was measured", "Add badges for each library"],
   "answer": 1, "why": "A list of tools says what you used, not whether it works. Numbers with their method, like recall@5 on 20 test cases, are proof a reviewer can check."},
  {"q": "With no API key set, your agent project swaps in a scripted model so its tests run for $0. Its eval report still names the real model and prints a success rate. Can that rate go in your portfolio README?",
   "options": ["Yes: the report names the model", "No: a scripted model tests the plumbing, not quality, so only a recorded run on the real model counts", "Yes, if the README calls it a beta number"],
   "answer": 1, "why": "A keyless run shows the code paths work, not how well a model does the task. Publish numbers from a real run, with its setup named beside them: model, backend and date."},
  {"q": "A reviewer clones your launch project, sets the backend to the real one, and the app stops at startup naming a missing module. The keyless stub backend works. What's the likely cause?",
   "options": ["The API key is wrong", "The real backend needs code from your earlier releases that this project doesn't carry, and the README didn't say so", "The tests are broken"],
   "answer": 1, "why": "A backend that imports an earlier project's modules fails at startup without them, before any key is used. Make the stub the cold-clone path, and say in the README what a real run needs."}
]}
```

## Next

The portfolio shows what you've built; what you learn and ship next is still unplanned:
[Day 100: Launch: Your Next 90 Days](../Day_100_next_90_days/next_90_days.md).
