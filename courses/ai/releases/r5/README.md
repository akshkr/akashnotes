# Atlas R5 · Launch

**Days 89 and 90.** R5 puts R2 (ask), R3 (investigate) and R4 (triage) behind one FastAPI app. Every
request takes the same path, in a fixed order: auth, kill switches, input cap, rate limit, a
tenant-scoped cache, a token reservation, the model router, then retries, breakers and fallbacks. Each
request ends with one event row. Day 89 wires it and runs it on staging. Day 90 proves it with
numbers: capacity on paper, an open-loop load test, a provider-outage drill, and SLOs with error budgets.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Integration tests passing | pending | `uv run pytest tests/test_integration.py` at the HTTP boundary: Day 89's 8 tests (auth, tenant isolation, rate limit, cache scope, fallback then degraded, SSE, canary stability, one event row per request), plus the composition root and the chaos switch |
| Staging p95, ask | pending | `scripts.smoke_staging <staging url> --replay 600`: Day 86's replay, 4 tenants at 1 request/s for 10 minutes; `ReplayReport.p95_ms`, checked against the event log |
| $ per request (mean) | pending | the event log's `cost_usd` over the staging replay: real `usage` × Day 85's prices (as of 2026-11, verify). Cache hits count, at $0. `python -m atlas.slo` splits it by route |
| Load-test p95 | pending | `scripts.load_test` Stage B on the reference backend: 0.2 → 0.5 → 1 → 2 requests/s, 60 s each, capped at $0.50. Open loop, timed from each scheduled send, 200s only. Reported at the highest step before the knee |
| Error budget left (availability) | pending | `python -m atlas.slo`: 1 − (1 − actual) ÷ (1 − target) over the event log. The target is 99.5% over 30 days, which allows 216 minutes of full outage. Every target is a placeholder until Stage B |

`uv run python -m scripts.launch_report results` builds the full launch block (evals, cost, latency,
the drill and every SLO) from the JSON files the scripts write to `results/`. The values stay *pending*
here until the course records its runs. Numbers from the stub backend aren't these numbers: the stub
prices toy tokens.

## Known failures

- **Tenant runbooks fail an online check.** Day 86's `cites_existing_doc` knows only the public docs. So
  an answer that cites `acme/runbook` fails it, and counts against the quality SLO.
- **The ask stream sends one chunk.** `ResilientLLM` calls `responses.create()` without streaming. So the
  answer arrives as one `token` event, and TTFT equals the answer time.
- **State lives in one process.** The semantic cache and the SQLite event log are per replica. A second
  replica lowers the hit rate and splits the SLO data. Quotas and kill switches are shared, through Redis.
- **A forced fallback hides its cost.** Under `atlas.ops fallback force`, answers carry no
  `fallback=true`, yet each costs about 10× more. Watch `model` and $ per request, not only errors.
- **Canaries bucket by API key.** A replay with three tenant keys puts zero or one key in a 10% canary.
  That's why `release_gate` issues 100 short-lived keys.
- **Likely Stage A bottlenecks.** SQLite calls on the event loop (`KeyStore.lookup` in auth,
  `EventLog.record` in `finish()`) and the cache's linear scan over every entry.
- **Not mounted.** Day 79's WebSocket route has no auth on the socket yet. Voice (Day 81) is off.

## Run it

```bash
cd courses/ai/releases/r5/solution
uv run pytest -q                                    # 36 tests: no key, no Redis, no server, $0
export ORBIT_DATA=../../../datasets/orbit           # pytest sets this for you; the app and scripts need it
export ATLAS_BACKEND=stub ATLAS_REDIS_URL=fake://   # no key; fake:// is an in-process Redis
uv run uvicorn atlas.api.app:create_app --factory --port 8000    # leave it running; go on in a 2nd terminal
uv run python -m scripts.seed_tenants               # 4 tenants; raw keys go to .atlas/staging_keys.json
uv run python -m scripts.smoke_staging http://localhost:8000     # needs the server
uv run python -m atlas.ui.main                      # needs the server; paste a key from staging_keys.json
uv run python -m scripts.load_test                  # offline demo against a toy server
uv run python -m atlas.slo --days 7                 # SLOs and $ per request from .atlas/events.db
uv run python -m scripts.launch_report --sample     # the README block, from sample data
```

Some commands need more:

- **A running server.** `smoke_staging`, the UI, `load_test --url` (keys in `ATLAS_LOAD_KEYS`) and
  `replay_traffic`.
- **Redis via compose** (`docker compose up -d redis`, then `ATLAS_REDIS_URL=redis://localhost:6379/0`).
  `fake://` lives inside one process, so another process can't reach the API's levers. So
  `scripts.chaos_drill`, `scripts.release_gate` and `python -m atlas.ops` (with `REDIS_URL` set) need a
  real Redis. They also need the server, and they read its `ATLAS_STATE_DIR`.
- **A key.** `ATLAS_BACKEND=reference`, Stage B, the staging replay and `openai_embed()` call the API.
  The reference backend also needs R2–R4's modules (`atlas/rag.py`, `graph.py`, `tools.py`,
  `triage.py`, `schemas.py`, `prompts/`), the constants they import from `atlas/config.py`, LangGraph's
  SQLite checkpointer and Postgres. None of these are in this folder. Without them, the app stops at
  startup with an error that names the missing module.

The first run downloads tiktoken's `o200k_base` file (about 3.6 MB) once; after that, everything above
runs offline. `ATLAS_TRIAGE=llm` in `atlas/jobs.py` imports Day 78's `llm_jobs`, which isn't here; the
default rules triage works. The Docker image, the full compose stack and the CI workflows (Days 82, 89
and 90) aren't in this folder either.

## Build it yourself

`starter/` is the same project with three functions left empty. Their tests fail until you write them:

| File | Function | What it does |
|---|---|---|
| `atlas/api/deps.py` | `build_deps()` | the composition root: settings → clients, pools, stores and services, each built once |
| `scripts/load_test.py` | `summarize()` | one load step's `LoadReport`: latency of answers only, and the three failure kinds kept apart |
| `atlas/slo.py` | `slo_report()` | each SLO's actual against its target, and the error budget left |

```bash
cd courses/ai/releases/r5/starter
uv run pytest -q                                    # red until all three functions work
```

Stuck? Compare with `solution/`. Don't edit `starter/` in the repo: `python3 tools/releases.py starters`
regenerates it from `solution/` and `release.toml`.

## What's inside

| File | What it holds | Built on |
|---|---|---|
| `atlas/config.py` | `Settings` from the `ATLAS_*` environment, checked once at boot | Days 82, 89 |
| `atlas/api/app.py` | `create_app()`: request id, CORS, body limit, the routes, `/healthz`, `/readyz` | Days 77, 82, 89 |
| `atlas/api/deps.py` | `Deps`, `build_pools()`, `build_deps()`: the composition root | Days 89, 90 |
| `atlas/api/pipeline.py` | the request path: `guard()`, `answer()`, `finish()`, `handle_ask()`, `handle_stream()` | Days 89, 90 |
| `atlas/api/events.py`, `models.py` | request and response models, `AgentEvent`, `sse_stream()` | Day 77 |
| `atlas/api/auth.py` | API keys, `Principal`, `require_scope()`, the `Plan` names | Days 83, 90 |
| `atlas/tenancy.py` | `tenant_key()`, `visible_tenants()`, filter-first search, two toy tenant runbooks | Day 83 |
| `atlas/quotas.py` | `PLANS`, the rate limiter, token quotas, stream slots, `count_tokens()` | Days 83, 90 |
| `atlas/services.py` | the `AtlasServices` seam and the reference adapters over R2–R4 | Days 77, 89 |
| `atlas/stubs.py` | keyless, tenant-aware stand-ins for R2–R4 | Day 89 |
| `atlas/resilience.py` | retries, breakers, `ResilientLLM`, `FakeAsyncClient`, degraded answers | Day 84 |
| `atlas/cache.py` | `SemanticCache`, `cache_scope()`, the offline `hashed_embed()` | Day 85 |
| `atlas/model_router.py` | `choose_model()`, prices, `cost_usd()` | Day 85 |
| `atlas/monitoring.py` | `RequestEvent`, `EventLog`, metrics, online checks, alert rules | Day 86 |
| `atlas/feedback.py` | the `/v1/feedback` route | Day 86 |
| `atlas/flags.py` | `release.toml`, sticky canary buckets, `canary_gate()` | Day 87 |
| `atlas/ops.py` | audited kill switches and the on-call CLI | Day 88 |
| `atlas/index_migration.py` | zero-downtime re-embedding, `openai_embed()` | Day 88 |
| `atlas/tracing.py` | `setup_tracing()`, `step_span()`, span summaries | Days 12, 42 |
| `atlas/jobs.py` | Redis clients, open issues, rules triage, RQ report jobs | Day 78 |
| `atlas/ui/app.py` | the SSE parser, safe markdown, steps folded into a chat | Day 79 |
| `atlas/ui/components.py` | generative-UI cards: registry, validation, safe HTML | Day 80 |
| `atlas/ui/main.py` | R5's UI: an API key per session, cards, feedback buttons | Day 89 |
| `atlas/chaos.py` | `ChaosClient` and `set_chaos()`: a fault switch for staging drills | Day 90 |
| `atlas/slo.py` | `SLOS`, `slo_report()`, `budget_minutes()`, `cost_per_request()` | Day 90 |
| `scripts/smoke_test.py` | the post-deploy smoke test | Day 82 |
| `scripts/replay_traffic.py` | a seeded replay of Orbit questions, `ReplayReport` | Day 86 |
| `scripts/game_day.py` | `DrillReport`, a drill on a simulated clock, the postmortem template | Day 88 |
| `scripts/seed_tenants.py`, `smoke_staging.py` | four staging tenants; per-tenant smoke and isolation checks | Day 89 |
| `scripts/load_test.py` | capacity math, the open-loop generator, `LoadReport`, a toy server | Day 90 |
| `scripts/chaos_drill.py` | the provider-outage drill: detect, mitigate, recover | Day 90 |
| `scripts/release_gate.py` | canary replay through `canary_gate()`, then promote or roll back | Day 90 |
| `scripts/launch_report.py` | `results/` → the README numbers; the eval floors | Day 90 |
| `release.toml`, `eval_thresholds.toml` | prompt pins and the canary; the launch eval floors | Days 87, 90 |
| `compose.yaml`, `.env.example` | Redis for local runs; every setting `Settings` reads | Days 78, 82, 89 |
| `tests/test_integration.py` | the 8 HTTP-boundary tests, the composition root, the chaos switch | Days 89, 90 |
| `tests/test_slo.py`, `test_load.py` | SLO and cost math; the load-test summary and a toy run | Day 90 |
| `tests/test_resilience.py`, `test_ui.py`, `test_renderer.py` | breakers and fallbacks; the SSE parser and safe markdown; card escaping | Days 84, 79, 80 |
