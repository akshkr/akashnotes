# Capstone R5, Part 1: Integrate & Harden

Twelve parts that each pass their own tests can still leak one tenant's answer to another. Put R5's cache before auth, and a Zephyr engineer who asks about `lease_seconds` gets 900, from Acme's private runbook, not the 120 in Zephyr's own. Integrating is fixing the order every request takes, building each part once, and proving both on staging.

## The big picture

```mermaid
flowchart TD
    U["Chat UI with cards (Days 79, 80)"] -->|"POST with an API key"| G["FastAPI app, then the shared guards (Days 77, 83, 88)"]
    G -->|"ask"| C{"Tenant-scoped cache (Day 85)"}
    C -->|"miss"| R["Reserve tokens, route, retry, fall back (Days 83 to 85)"]
    R --> S["R2's cited answer"]
    G -->|"investigate, 20,000 tokens reserved"| I["R3's investigator graph"]
    G -->|"triage"| T["R4's proposal, never a write"]
    C -->|"hit, $0"| E[("One event row per request (Day 86)")]
    S --> E
    I --> E
    T --> E
```

R5 puts three releases behind one FastAPI app: R2's cited answers from [Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md), R3's investigator from [Day 61](../../Phase_6_Agents/Day_061_capstone_r3_investigator/capstone_r3_investigator.md) and [Day 62](../../Phase_6_Agents/Day_062_capstone_r3_ship/capstone_r3_ship.md), and R4's triage from [Day 76](../../Phase_8_Safety_and_Security/Day_076_capstone_r4_triage/capstone_r4_triage.md). Every route passes the same guards. Only `ask` then takes the cache, the router and the model pools. The app is from [Day 77](../Day_077_fastapi_serving/fastapi_serving.md), report jobs from [Day 78](../Day_078_async_jobs/async_jobs.md), the chat UI from [Day 79](../Day_079_chat_uis_streaming/chat_uis_streaming.md) with [Day 80](../Day_080_generative_ui/generative_ui.md)'s cards, and the staging deploy from [Day 82](../Day_082_containerize_deploy/containerize_deploy.md). Keys, tenants and quotas are [Day 83](../Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md)'s, resilience [Day 84](../Day_084_reliability_fallbacks/reliability_fallbacks.md)'s, the cache and router [Day 85](../Day_085_caching_cost_scale/caching_cost_scale.md)'s, and the event log [Day 86](../Day_086_monitoring_feedback/monitoring_feedback.md)'s. Prompt pins and the canary come from [Day 87](../Day_087_shipping_changes_safely/shipping_changes_safely.md), and kill switches from [Day 88](../Day_088_operating_ai_systems/operating_ai_systems.md).

A **composition root** is the one function that builds every long-lived object at startup. **Staging** is a production-like copy where you prove a deploy before users arrive. The **backend** setting picks what answers behind the routes: `reference` runs R2–R4 against the model, and `stub` swaps in keyless stand-ins.

> **Coming from Software Engineering?** It's a middleware chain with one startup factory: every request passes the same filters in order, and no handler ever builds its own database client.

## What this release adds

### One request, by hand

Acme's on-call engineer, on the free plan, asks "What lease_seconds should our nightly ETL queue use?"

```mermaid
sequenceDiagram
    participant E as Acme engineer
    participant A as Atlas app
    participant C as Cache
    participant Q as Redis quotas
    participant M as Router and model
    participant L as Event log
    E->>A: POST /v1/ask with Acme's key
    Note over A: auth, kill switches, input cap, request 1 of 60 this minute
    A->>C: look up under Acme's scope
    C-->>A: miss
    A->>Q: reserve a worst-case estimate, 2,316 tokens
    A->>M: gpt-6-luna at low effort, an exact config key
    M-->>A: 900, citing acme/runbook, and the check passes
    A->>C: store it, since it passed
    A->>Q: settle to the real usage
    A->>L: one row of ids, tokens, cost and flags
```

Every guard can say no before a token is spent, here at the free plan's limits:

| Stage | Built on | When it says no |
|---|---|---|
| Auth: key to tenant, plan and scopes | Day 83 | 401 without a valid key, 403 without the route's scope |
| Kill switches | Day 88 | 503 if the route is paused, 429 past the tenant's hourly cap |
| Input cap | Day 83 | 413 `input_too_large` past 2,000 tokens |
| Rate limit | Day 83 | 429 with `Retry-After` past 60 requests a minute |
| Token reservation | Day 83 | 429 `quota_exceeded` past 200,000 tokens a day |

The reservation is a worst-case estimate: the request's 16 tokens, 1,500 for retrieved context, and the plan's 800 output tokens. Settling corrects it, up or down. After it, a model problem no longer returns an error. The router escalates once to gpt-6.1-terra if the cheap answer fails its check. If gpt-6-luna is down, retries and breakers move to a fallback model. If every model is down, the user gets a degraded 200: cited links from a keyword search, with no generated text.

The call takes about 2,400 input and 250 output tokens (illustrative). On gpt-6-luna that's 2,400 × $0.10 per 1M plus 250 × $0.50 per 1M, about $0.00037 (prices as of 2026-11; verify). Then `finish()` writes the request's one row, illustrative here:

```json
{"request_id": "5f1c9e0a", "ts": 1796121780.0, "tenant_id": "acme",
 "route": "ask", "model": "gpt-6-luna", "variant": "control",
 "status": 200, "latency_ms": 1850.0, "ttft_ms": null,
 "input_tokens": 2400, "output_tokens": 250, "cost_usd": 0.000365,
 "cached": false, "fallback": false, "degraded": false, "citations": 1}
```

It holds metrics, never the question or answer. A cache hit writes one too, at $0. The guard, cache and model stages also open [Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)'s trace spans.

### Why this order

These swaps break the system while every part still passes its tests:

| Wrong order | What breaks |
|---|---|
| Cache before auth | No tenant in the key yet, so Zephyr gets Acme's 900 |
| Reservation before the cache, on `/v1/ask` | Near the daily cap, a $0 cache hit gets a 429. The stream route accepts this cost: it must say no before its 200 goes out |
| SDK retries under `ResilientLLM` | The SDK retries twice by default, so 3 attempts become 9 calls per model in an outage |
| Caching every answer | An answer that failed its check is served again on every repeat |

> **Watch out:** `/readyz` checks Redis, Postgres and the index, never the model. A readiness check that calls the provider takes every replica out of rotation during an outage, so even the degraded answers stop.

### The composition root

```mermaid
flowchart TD
    S["Settings from ATLAS_* env, checked at boot (Day 82)"] --> B["build_deps()"]
    B --> K["Model client: AsyncOpenAI, or a fake on stub"]
    K -->|"outside prod"| X["Chaos switch for drills (Day 90)"]
    X --> P["One ResilientLLM pool per model, shared breakers"]
    B --> R["Redis: async for quotas, sync for kill switches"]
    B --> V["Services: R2 to R4, or stubs"]
    P --> D["Deps, held by the app for its whole life"]
    R --> D
    V --> D
```

`create_app()`'s lifespan calls `build_deps()` once. Routes read `app.state.deps` and never build a client, so one place answers "which retry policy is live?" The tests swap the whole backend with two settings, `ATLAS_BACKEND=stub` and `ATLAS_REDIS_URL=fake://`.

## The code

This is `build_deps()` from `atlas/api/deps.py`, one of the starter's three empty functions, solved. `STRONG` is Day 85's escalation model, `ParseShim` routes `ResilientLLM`'s calls to R2's structured `.parse()`, and `FakeAsyncClient` is Day 84's offline model.

```python
# script_id: day_089_capstone_r5_integrate/build_deps
# fragment: atlas/api/deps.py in the R5 folder; its tests run it
def build_deps(settings: Settings) -> Deps:
    """The composition root: every long-lived object, built once at
    startup by create_app's lifespan."""
    # the model list: default, fallbacks, then the strong one, no repeats
    models = list(dict.fromkeys(
        [settings.model, *settings.fallback_models, STRONG]))
    client = None
    if settings.backend == "reference":
        from openai import AsyncOpenAI
        # ResilientLLM is the ONE retry layer, so the SDK never retries
        client = AsyncOpenAI(timeout=30.0, max_retries=0)
    ops_redis = get_sync_redis(settings.redis_url)   # Day 88's levers
    if client is not None:
        inner = ParseShim(client)
    else:                                   # the stub backend: no key
        inner = FakeAsyncClient(FaultInjector({}))
    if settings.env != "prod":              # Day 90: staging can fail
        inner = ChaosClient(inner, ops_redis)
    pools, breakers = build_pools(inner, models)
    redis = get_redis(settings.redis_url)   # Day 83's quotas
    state = settings.state_dir
    state.mkdir(parents=True, exist_ok=True)
    return Deps(
        settings=settings, redis=redis, ops_redis=ops_redis,
        services=load_services(settings),
        llms=pools, breakers=breakers,
        cache=SemanticCache(_embedder(settings),
                            threshold=settings.cache_threshold),
        events=EventLog(state / "events.db"),
        keys=KeyStore(str(state / "keys.db")),
        quotas=TokenQuota(redis), limiter=RateLimiter(redis),
        release=ReleaseWatcher(settings.release_file),
        chunks=load_chunks(settings.data_dir),
        client=client)
```

The wrapping order matters: the chaos wrapper sits under the pools, so a drill trips the same breakers a real outage would. Prod never gets the wrapper, and `Settings` refuses a stub backend there.

The whole project is in [the R5 folder](../../releases/r5/). In its `starter/`, fill in `build_deps()` from this page. The starter also leaves `summarize()` and `slo_report()` empty, which [Day 90](../Day_090_capstone_r5_launch/capstone_r5_launch.md) covers. Run `uv run pytest -q` there until all 52 tests pass. They need no key, no Redis and no server, and cost $0.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Integration tests passing | pending | `uv run pytest tests/test_integration.py` at the HTTP boundary: 8 tests (auth, tenant isolation, rate limit, cache scope, fallback then degraded, SSE, canary stability, one event row per request), plus the composition root, the chaos switch, route scopes and the router's escalation |
| Staging p95, ask | pending | `scripts.smoke_staging <staging url> --replay 600`: Day 86's replay, 4 tenants at 1 request/s for 10 minutes; `ReplayReport.p95_ms`, checked against the event log |
| $ per request (mean) | pending | the event log's `cost_usd` over the staging replay: real `usage` × Day 85's prices. Cache hits count, at $0. `python -m atlas.slo` splits it by route |
| Known failures | listed in the README | tenant runbooks fail the online `cites_existing_doc` check; the ask stream sends one chunk; the cache and event log live in one process |

The values stay pending until the course records its runs. Stub-backend runs price toy tokens, so never publish them. The reference backend also needs R2–R4's modules, which the R5 folder doesn't hold; [the releases page](../../releases/README.md) explains why.

Cost: about $1 on gpt-6-luna for the 10-minute staging replay (illustrative; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A multi-tenant LLM API checks its answer cache before it checks the API key. The cache key is the question text. Tenant B asks the same question tenant A asked earlier. What happens?",
   "options": ["Tenant B gets a fresh answer, because keys differ", "Tenant B can get tenant A's answer, private sources included", "The request fails with 401 before the cache"],
   "answer": 1, "why": "Before auth there's no tenant to put in the cache key, so one tenant's answer is served to another. Check the key first, then scope the cache by tenant."},
  {"q": "An app's own retry layer tries each model 3 times, and the SDK client underneath keeps its default of 2 retries. The provider returns 503 for every call. How many calls reach the provider per model?",
   "options": ["3", "5", "9"],
   "answer": 2, "why": "Each of the 3 outer attempts makes 3 SDK calls. Keep one retry layer and set the SDK's max_retries to 0, so the breaker sees every failure."},
  {"q": "A streaming LLM endpoint reserves a worst-case 2,300 tokens against the tenant's daily quota before it sends its 200, then checks its semantic cache. A tenant 1,000 tokens under its cap streams a question that's cached. What happens?",
   "options": ["The cached answer streams back at $0", "A 429, though the answer would cost nothing", "The cached answer streams back, and 2,300 tokens are charged"],
   "answer": 1, "why": "A stream must refuse before its 200 goes out, so it reserves first, and 2,300 tokens don't fit under the cap. A plain JSON route can check the cache first and reserve only on a miss."}
]}
```

## Next

Nobody has measured R5's p95 at 2 requests a second, or what users get when gpt-6-luna is down; [Day 90: Capstone R5, Part 2: Launch & Prove It](../Day_090_capstone_r5_launch/capstone_r5_launch.md) proves the launch with numbers.
