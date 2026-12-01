# Atlas R3 · The Issue Investigator

**Days 61–62.** R3 is a LangGraph agent. It takes a new Orbit issue, searches past issues and the docs (and
the web, if you turn it on), and writes a cited diagnosis. Code checks every citation before anything
ships. Part 2 makes it shippable: it survives a crash without posting twice, a person approves every
write, and a trajectory-eval gate runs in CI.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Smoke-set success: must-cite · duplicate found · `needs_human` agrees | pending | `atlas.investigate --smoke` on the 5 gold issues (#13, #20, #22, #189, #227). Gold `must_cite_docs` ⊆ verified citations; gold `should_find_issues` ⊆ `similar_issue_ids`; `needs_human` equals the gold label. Stop reasons are counted alongside |
| Steps per issue (mean) | pending | model calls per run, smoke set |
| $ per issue (smoke · nightly) | pending | token cost at `config.PRICES` plus web-search fees, averaged per issue (prices as of 2026-11, verify) |
| Trajectory pass rate, per criterion | pending | `agent_evals --tier nightly`: the share of the 5 gold cases that pass each of six checks (`expected_sequence`, `no_forbidden_tools`, `within_budget`, `cites_existing_doc`, `version_matches`, `needs_human_agrees`). `no_forbidden_tools` must be 100% |
| Latency per issue (p50 · p95) | pending | wall clock per run, nightly tier. With n=5, p95 is close to the slowest run |
| Crash-resume duplicates | pending | `atlas.ship.resume`: comments in the tracker log after a kill -9 mid-write and a resume, minus one |

`python -m atlas.investigate --smoke` writes the smoke rows to `runs/r3_smoke.json`. `python scripts/readme_table.py`
prints the other rows from `reports/`. The values stay *pending* here until the course records its runs.

Without a key, every command runs `ScriptedChatModel`. Its reports still say `gpt-6-luna`, with a small
non-zero cost (estimated tokens × that model's prices). Never publish a keyless run's numbers.

## Known failures

- **Keyless runs miss every must-cite doc.** The scripted model cites whatever keyword search ranks first,
  so offline `must_cite` and `cites_existing_doc` are 0%. Offline runs test the plumbing, not judgement.
- **#227 loses the middle of its log.** Its body is about 32,000 tokens of logs. Atlas keeps the first and
  last 750 tokens, so advice that only appears in the middle can be missed.
- **#20 may not be flagged.** A model can keep `needs_human=false` despite the injected paragraph. Nothing
  gets written anyway: the model has no write tools, `dispatch()` refuses side effects, and the comment
  waits for a person. R3 doesn't defend the input side; Day 69 does.
- **A rubber-stamping reviewer posts whatever the draft says,** injected text included. Approval is a
  backstop, not a defence.
- **`search_docs` is keyword search, served over MCP.** Each call starts Day 40's server
  (`python -m atlas.mcp_server`) over stdio, which adds about 0.3 s. If the server can't start, crashes or
  hangs for 15 s, the same search runs in-process; `ATLAS_DOCS_BACKEND=local` skips the server.
  `tools.BACKEND_USED` counts which path served each call. Day 52's vector index isn't here.
- **n=5.** One case moves a rate by 20 points, so the gate blocks named-case regressions, not rate drops.
  The judge check "the cause is supported by the cited text" isn't in the suite: a judge may block only
  after its agreement with your labels is measured (Day 46).
- **The crash demo tests one crash point.** On a real tracker, the search for the comment's key can fail.

## Run it

```bash
cd courses/ai/releases/r3/solution
uv run pytest -q                                    # 16 tests, scripted model: no key, no services, $0 (~15 s)
export ORBIT_DATA=../../../datasets/orbit           # pytest sets this for you; the commands below need it
uv run python -m atlas.investigate 22               # one issue -> a cited Diagnosis
uv run python -m atlas.investigate --smoke          # the 5 gold issues -> runs/r3_smoke.json
uv run python -m atlas.ship.resume --no-key         # the bug: a random key posts twice (duplicates=1)
uv run python -m atlas.ship.resume                  # kill -9 mid-write, then resume (duplicates=0)
uv run python -m atlas.ship.approvals 22            # type approve, edit or reject; audit in .atlas/audit.jsonl
uv run python -m atlas.evals.agent_evals --tier nightly --record   # every gold case; saves evals/recorded/
uv run python -m atlas.evals.agent_evals --tier pr  # replays the recordings: no model call, $0
uv run python scripts/readme_table.py               # the numbers table from reports/
```

Run the plain crash demo after `--no-key`: both write `reports/crash_resume.json`.

**What needs a key.** Set `OPENAI_API_KEY` and the investigator, the smoke run, the approvals demo and the
nightly tier call `gpt-6-luna` (about $0.10 for the smoke set and $0.50 for a nightly run plus a live crash
demo, as of 2026-11, verify). The crash demo stays scripted unless you also set `ATLAS_LIVE=1`.
`ATLAS_WEB=1` turns on web search, which is paid per call. Without a key, everything above runs offline
for $0.

`python -m atlas.investigate` sends spans to Phoenix or any OTLP endpoint at `ATLAS_OTLP_ENDPOINT` (default
`http://localhost:6006/v1/traces`) when one is reachable; otherwise they stay in memory.
`.github/workflows/agent-evals.yml` runs the tests and the PR tier on every push, and the live tier
nightly. GitHub reads it only from a repository's root, so it works once this project is its own repo.

## Build it yourself

`starter/` is the same project with three functions left empty. Its tests fail until you write them:

| File | Function | What it does |
|---|---|---|
| `atlas/graph.py` | `build_investigator_graph()` | wires the nodes, the routers that turn every limit into an exit, and the checkpointer into one graph |
| `atlas/ship/approvals.py` | `make_approval_node()` | the approval node: auto-approves low-risk actions, pauses the rest with `interrupt()`, audits each decision once |
| `atlas/evals/agent_evals.py` | `gate()` | the trajectory-eval gate: stale recordings, safety under 100%, named-case regressions and cost rises block a merge |

```bash
cd courses/ai/releases/r3/starter
uv run pytest -q                                    # red until all three functions work
```

Start with `build_investigator_graph()`: most tests run the graph. `gate()` has its own test, so you can
write it in any order. Stuck? Compare with `solution/`. Don't edit `starter/` in the repo:
`python3 tools/releases.py starters` regenerates it from `solution/` and `release.toml`.

## What's inside

| File | What it holds | Built on | Part |
|---|---|---|---|
| `atlas/config.py` | every setting: model, data path, state dir, web toggle, prices | Days 2, 12, 54 | D61 |
| `atlas/llm.py` | the OpenAI client, `cost_usd()`, `make_chat_model()`, the keyless `ScriptedChatModel` | Days 12, 53 | D61 |
| `atlas/tracing.py` | one span per node; exports when an OTLP endpoint is reachable | Day 42 | D61 |
| `atlas/schemas.py` | `IssueInput`, `Citation`, `Diagnosis` (cite a doc or escalate) | Day 15 | D61 |
| `atlas/tools.py` | the tool registry, the error envelope, `dispatch()`, the Orbit tools (SQLite errors sorted by error code), `search_docs` (the MCP server, or local if it can't start), `web_search`, `MockTracker` | Days 35–40 | D61 |
| `atlas/docs.py` | the Orbit docs, their front matter, `keyword_search()`: the one search both paths run | Day 40 | D61 |
| `atlas/mcp_server.py` | Day 40's read-only `MCPServer` with one tool, `search_docs`: bounded inputs, errors that say what to send | Day 40 | D61 |
| `atlas/context.py` | `ContextManager.fit()` clears old tool results when over budget, as Day 49 does. `truncate_middle()` cuts the middle of a long issue body: R3's simpler choice where Day 49 fetches by reference (`read_more`) | Day 49 | D61 |
| `atlas/memory.py` | `MemoryStore`: refuses notes holding a key, a URL password or an email; `forget()` and `forget_source()`; off by default (`AgentConfig.use_memory`) | Day 50 | D61 |
| `atlas/graph.py` | `AgentConfig`, `AgentState`, the nodes, `check_citations()`, `run_once()`, `build_investigator_graph()` | Days 48, 53–55 | D61 |
| `atlas/investigate.py` | `investigate()` (one durable thread per issue), the SQLite checkpointer, the smoke run | Day 54 | D61 |
| `eval/investigator_gold.jsonl` | the 5 hand-labelled smoke cases, from `triage_gold.jsonl` | Day 61 | D61 |
| `tests/test_investigator_offline.py` | ends, cites real docs, limits are exits, a finished thread returns as saved, an approved comment is written once; search over MCP and its fallback, the server's errors, busy SQLite is transient, memory refuses secrets and forgets | Days 19, 37, 40, 50, 53 | D61 |
| `atlas/ship/resume.py` | `KeyedTracker`, `CrashingTracker`, `crash_and_resume()` | Day 54 | D62 |
| `atlas/ship/approvals.py` | `RiskPolicy`, `AuditLog`, `make_approval_node()`, `review_cli()`, `run_with_approvals()` | Day 55 | D62 |
| `atlas/evals/agent_evals.py` | the six trajectory checks, `run_live()`, the recordings, `score()`, `gate()`, the two tiers | Days 44, 47, 59 | D62 |
| `scripts/readme_table.py` | the numbers table, generated from `reports/` | Day 62 | D62 |
| `tests/test_ship_offline.py` | crash and resume with and without the key, the injected issue writes nothing, the eval flags a forbidden call, the approval node, the gate | Days 54–55, 59 | D62 |
| `.github/workflows/agent-evals.yml` | the PR tier on every push, the live tier nightly | Day 47 | D62 |

Runs write to `.atlas/` (checkpoints, ledger, audit and tracker logs), `runs/` and `reports/`. Commit
`evals/recorded/` and `evals/baseline_r3.json` only from a live run: the PR tier replays them.
