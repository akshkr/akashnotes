# Capstone R5, Part 2: Launch & Prove It

Nobody knows Atlas's p95 at 2 requests a second, what users see when gpt-6-luna goes down, or what one answer costs. R5 runs on staging, but "it works" isn't a launch: each of those needs a number a script measured.

## The big picture

```mermaid
flowchart TD
    L["load_test: arrivals on a schedule (Day 90)"] --> A["R5 API: auth, quotas, cache (Days 83, 85, 89)"]
    A --> R["router, retries, breakers, fallback (Days 84, 85)"]
    R --> C["ChaosClient: a fault switch, staging only (Day 90)"]
    C --> M["gpt-6-luna, then gpt-6.1-terra"]
    D["chaos_drill (Day 90)"] -->|"take luna down"| C
    A -->|"one row per request"| E[("event log (Day 86)")]
    E --> S["slo_report: SLOs, budgets, $ per request (Day 90)"]
```

Part 2 adds instruments around the staging deploy from [Day 89](../Day_089_capstone_r5_integrate/capstone_r5_integrate.md). A **load test** sends traffic at set rates and times what users wait. A **chaos drill** breaks one part on purpose and times the response. [Day 86](../Day_086_monitoring_feedback/monitoring_feedback.md)'s event log then shows whether Atlas kept its promises.

> **Coming from Software Engineering?** It's a production-readiness review: load test, failure drill, SLOs. The new part is the bottleneck: Atlas runs out of the provider's tokens per minute long before CPU.

## What this release adds

### Capacity on paper

A provider caps each organization's **tokens per minute** (TPM) and requests per minute; whichever runs out first returns 429s. An ask is about 3,500 input and 400 output tokens (illustrative; Stage B measures it).

| Step | Arithmetic | Result |
|---|---|---|
| Target load | 2 requests a second | 120 asks a minute |
| Tokens the provider must accept | (3,500 + 400) × 2 × 60 | 468,000 TPM |
| With 30% cache hits ([Day 85](../Day_085_caching_cost_scale/caching_cost_scale.md)) | 468,000 × 0.7 | 327,600 TPM |
| [Day 84](../Day_084_reliability_fallbacks/reliability_fallbacks.md)'s token bucket, at 80% of a 500,000 TPM limit | 500,000 × 0.8 ÷ 60 | about 6,667 tokens a second (400,000 TPM) |

So 2 requests a second fits under the bucket only with those cache hits. Read your real limits on your organization's limits page, the fallback model's too: an outage sends every request there.

### The load test, open loop

A naive load test runs 8 virtual users, each waiting for its reply before sending again: a **closed loop**. When the server slows, it sends less, so it reports a calm p95 while real users queue. That blind spot is called coordinated omission.

```mermaid
flowchart TD
    P["Draw every arrival time up front: random gaps, mean 1 ÷ rps"] --> S["Send each request on time, never waiting for replies"]
    S --> T["Time it from its scheduled send"]
    T --> K["200s only: p50, p95, p99, time to first token"]
    T --> X["Failures: three kinds, kept apart"]
```

An **open loop** keeps to its schedule, so a slow server shows up as slow answers. The test ramps 0.2 → 0.5 → 1 → 2 requests a second, 60 seconds each. Capacity is the step before the **knee**, where p95 starts climbing fast. Each failure kind has its own fix:

| Column | What it counts | Who fixes it |
|---|---|---|
| `error_rate` | 5xx, or a dropped connection (status 599) | you, before launch |
| `own_429_rate` | Atlas's own limiter or quota said no ([Day 83](../Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md)) | a plan setting |
| `provider_429_rate` | the provider pushed back and Atlas answered anyway, with a fallback or a degraded answer | capacity |

Run it twice. Stage A uses the stub backend: no tokens are bought, so anything that breaks is Atlas's own code. Stage B uses the real model, capped at $0.50 for the whole run.

> **Watch out:** Load-test with one free-plan key and `own_429_rate` climbs toward 100%. You measured the free plan's quotas (60 requests a minute, 200,000 tokens a day), not Atlas's capacity. Use R5's `internal` plan, meant for load-test and release-gate keys.

### The chaos drill: a provider outage

The drill takes gpt-6-luna down on staging for 5 minutes while traffic flows. `ChaosClient` wraps the model client; `set_chaos()` writes the dead model into the audited override hash that holds [Day 88](../Day_088_operating_ai_systems/operating_ai_systems.md)'s runbook levers. Every replica sees the fault within 2 seconds.

```mermaid
sequenceDiagram
    participant D as chaos_drill
    participant O as Overrides (Redis)
    participant A as Atlas API
    participant L as Event log
    D->>O: chaos_down = gpt-6-luna
    A->>O: read every 2 s
    Note over A: luna returns 503s, the breaker opens, terra answers
    A->>L: rows with fallback = true
    D->>L: check the alert rules every 10 s
    L-->>D: fallback_surge fires: time to detect
    D->>O: force_fallback = 1, the runbook's lever
    D->>O: fault off, lever undone
```

Day 84's fallback keeps answering, so the error rate stays near 0 and R5's availability rule (error rate over 2%) stays quiet. The drill adds `fallback_surge`, which pages when over 20% of answers in 5 minutes are fallbacks. Day 86's spend rule can't help: it needs 10 straight minutes of breaches, longer than the drill.

| Drill report field | What it times or counts |
|---|---|
| `availability` | non-5xx share during the fault; degraded answers count as up |
| `fallback_share`, `degraded_share` | not answered by luna; answered with doc quotes only |
| `mttd_s` | fault on → first alert |
| `mitigated_s`, `mttr_s` | fault on → the lever pulled; fault on → alerts clear |
| `recovered_s` | fault off → the first answer from luna again |

A terra answer costs 10× a luna one: $0.0055 against $0.00055 for the ask above (prices as of 2026-11, verify). So an outage users never notice still shows in $ per request.

### SLOs and error budgets

A **service-level indicator** (SLI) judges one request: did this ask finish under 4 seconds? A **service-level objective** (SLO) is its target: 95% of asks, over 30 days. The **error budget** is the failure the target allows. At 99.5% availability over 30 days, that's 0.005 × 30 × 24 × 60 = 216 minutes of full outage.

| SLO | A request is good when… | Target |
|---|---|---|
| availability | its status is under 500 (degraded counts) | 99.5% |
| ask_latency | a 200 ask took 4,000 ms or less | 95% |
| ttft | its first token came within 1,500 ms | 95% |
| quality | Day 86's online checks on it passed | 95% |
| ask_cost | a 200 ask cost $0.002 or less | 95% |

`budget_left = 1 − (1 − actual) ÷ (1 − target)`. An actual of 99.7% against 99.5% gives 1 − 0.003 ÷ 0.005 = 0.4: 40% of the budget left. Budget left means you can ship; budget spent means reliability work comes first. The latency limits are placeholders: set each to Stage B's p95 times about 1.5, and revisit after a week of traffic.

## The code

This is the starter's empty `summarize()` from `scripts/load_test.py`, solved. A `Shot` is one request's outcome: its latency, status, tokens, cost and whether a fallback absorbed it. `pct()` is Day 86's nearest-rank percentile.

```python
# script_id: day_090_capstone_r5_launch/summarize
# fragment: scripts/load_test.py in the R5 folder; its tests run it
def summarize(rps: float, shots: list[Shot], elapsed_s: float,
              aborted: int) -> LoadReport:
    """One step's LoadReport: latency of answers (200s) only, and the
    three failure kinds kept apart."""
    n = len(shots)

    def share(test) -> float:
        # a share of every shot sent, not only of the answers
        return round(sum(map(test, shots)) / n, 4) if n else math.nan

    ok = [s for s in shots if s.status == 200]    # answers, not fast 429s
    lat = [s.latency_ms for s in ok]
    ttft = [s.ttft_ms for s in ok if s.ttft_ms is not None]
    tokens = sum(s.tokens for s in shots)
    return LoadReport(
        rps_target=rps,
        rps_achieved=round(n / elapsed_s, 2),
        n=n,
        p50_ms=pct(lat, 50),
        p95_ms=pct(lat, 95),
        p99_ms=pct(lat, 99),
        ttft_p95_ms=pct(ttft, 95),
        error_rate=share(lambda s: s.status >= 500),    # 599: dropped
        own_429_rate=share(lambda s: s.status == 429),
        provider_429_rate=share(lambda s: s.absorbed),  # fallback, degraded
        tokens_per_min=round(tokens * 60 / elapsed_s),
        cost_usd=round(sum(s.cost for s in shots), 4),
        aborted=aborted,
    )
```

Latency comes from the 200s alone: a 429 returns in milliseconds, and counting it would make an overloaded step look fast.

The whole project is in [the R5 folder](../../releases/r5/). In its `starter/`, fill in `summarize()` from this page, then write `slo_report()` in `atlas/slo.py` (and `build_deps()`, which [Day 89](../Day_089_capstone_r5_integrate/capstone_r5_integrate.md) covers). Run `uv run pytest -q` there until all 52 tests pass. They use offline stand-ins, so they need no key and cost $0.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Load-test p95 | pending | `scripts.load_test` Stage B on the reference backend: 0.2 → 0.5 → 1 → 2 requests/s, 60 s each, capped at $0.50. Open loop, timed from each scheduled send, 200s only. Reported at the highest step before the knee |
| Staging p95, ask | pending | `scripts.smoke_staging <staging url> --replay 600`: Day 86's replay, 4 tenants at 1 request/s for 10 minutes |
| $ per request (mean) | pending | the event log's `cost_usd` over the staging replay: real `usage` × Day 85's prices (as of 2026-11, verify). Cache hits count, at $0 |
| Error budget left (availability) | pending | `python -m atlas.slo`: 1 − (1 − actual) ÷ (1 − target) over the event log, against 99.5% over 30 days |
| Known failures | listed in the README | tenant runbooks fail an online check; the ask stream sends one chunk; a forced fallback hides its cost; state lives in one process |

`uv run python -m scripts.launch_report results` builds the full launch block, drill and SLOs included. The values stay pending until the course records its runs.

Cost: Stage B should spend about $0.12 of its $0.50 cap (illustrative); the whole launch, drill and release gate included, about $1–5 on gpt-6-luna (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A load test runs 8 virtual users, each waiting for its reply before sending the next request. The server is overloaded, yet the p95 of its 200 answers looks calm. Why?",
   "options": ["The users send less as the server slows, so the queue real users would hit is never measured", "Eight users are too few to produce a p95", "The server returns 429s, which are fast"],
   "answer": 0, "why": "A closed loop slows down with the server. An open loop sends on a fixed schedule and times each request from its scheduled send, so slowness shows."},
  {"q": "During a 5-minute provider-outage drill, the primary model returns only errors, yet the error-rate alert never fires. What's the likely reason?",
   "options": ["The alert's threshold is too high", "Fallbacks answer every request, so errors stay near zero; page on the fallback share instead", "The drill didn't reach the model client"],
   "answer": 1, "why": "Good fallbacks hide an outage from the error rate. The outage still shows in which model answered and in cost per request."},
  {"q": "An availability SLO targets 99.5% over 30 days. This month's actual is 99.7%. How much of the error budget is left?",
   "options": ["99.7%", "60%", "40%"],
   "answer": 2, "why": "Budget left is 1 − (1 − actual) ÷ (1 − target) = 1 − 0.003 ÷ 0.005 = 0.4. You've spent 60% of the allowed failure."}
]}
```

<details><summary>Go deeper: from staging to production</summary>

R5 ships two more scripts. `scripts/release_gate.py` replays traffic through [Day 87](../Day_087_shipping_changes_safely/shipping_changes_safely.md)'s canary, then moves it one step: 10 → 25 → 50 → 100%, or rolls it back to 0%. It computes the citation rate only on replayed gold questions, whose right citations are known, and reports how many it judged (`n_gold`). A person runs each step and leaves bake time between runs. At 100% there's no control left to compare with, so pinning the candidate is a reviewed PR.

`scripts/launch_report.py --gate eval_thresholds.toml` exits 1 if any eval is below its floor or missing, so a CI job can block the release.

</details>

## Next

Every Atlas answer still comes from a hosted API, under someone else's prices and limits; [Day 91: Open-Weight Models & Local Inference](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md) runs a model you host yourself.
