# Monitoring, Online Evals & Feedback Loops

Atlas can give wrong answers for days while every dashboard stays green. After a bad re-index dropped `troubleshooting-memory` from the index, a third of answers to "What prefetch value is safe on Orbit 3.2.x?" said "I don't know" or quoted the 2.x page (illustrative). p95 latency held at 2.7 s and cost at $0.0004 a request, so nothing alerted.

## The big picture

```mermaid
flowchart TD
    U["User asks Atlas"] --> A["Atlas API answers"]
    A -->|"one event per request"| L[("Event log")]
    A -->|"after the reply"| C["Checks on every answer, a judge on 10%"]
    C -->|"scores"| L
    U -->|"thumbs up or down"| L
    L --> M["Metrics over a window"]
    M --> R{"Alert rules"}
    R -->|"page or ticket"| O["On-call engineer"]
    L -->|"failures, sampled questions"| D["New eval cases and a replay set"]
```

Each request leaves an **event**: one row of facts about it. **Online evals** grade live answers with checks that need no answer key, because live traffic has none. **Alert rules** turn the scores, latency and cost into a page, which wakes someone now, or a ticket, which waits for the morning. The failures flow back into the eval set.

> **Coming from Software Engineering?** Rate, errors and duration carry over from any web service. Quality is the new axis: a wrong answer returns 200 in 2 s. So you check the response body, like a synthetic monitor that reads the page instead of trusting the status code.

## How it works

### 1. Log one event per request

The API writes one row as each request finishes, keyed by the `request_id` it also returns to the client:

```json
{"request_id": "req-7f3a", "ts": 1795166045.0, "tenant_id": "acme",
 "route": "/v1/ask", "model": "gpt-6-luna", "status": 200,
 "latency_ms": 2140, "input_tokens": 2400, "output_tokens": 300,
 "cost_usd": 0.0004, "citations": 1}
```

A **metric** is a number over a window of these rows: error rate, p95 latency ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)), dollars per request. One metric watches the inputs: **drift**, whether this week's questions still look like last month's. The cost here is 2,400 input tokens at $0.10 per 1M plus 300 output at $0.50 per 1M (`gpt-6-luna`, as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing)).

### 2. Grade answers without an answer key

Offline evals compare against gold answers ([Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)). Live, ask what the request itself can settle. One stale answer to the prefetch question, "On Orbit 2.x, prefetch can't be set from the environment", citing `environment-variables-2x`:

| Check | Runs on | This answer |
|---|---|---|
| Cites only pages retrieval returned | every request, in code | pass |
| Names only the question's version | every request, in code | **fail**: says 2.x |
| Doesn't say "I don't know" | every request, in code | pass |
| [Day 45](../../Phase_5_Evaluation_and_Observability/Day_045_llm_as_judge/llm_as_judge.md)'s `wrong_version` judge | a 10% sample, after the reply | **fail** |

Code checks are free, so they cover all traffic. The judge, `judge(rule, claims)`, costs a model call, so it grades a sample picked by hashing the request id: a retry gets the same in-or-out decision. Use a judge you validated as on [Day 46](../../Phase_5_Evaluation_and_Observability/Day_046_judge_validation/judge_validation.md). Each verdict becomes a score row: request id, check name, pass or fail, and its source (code, judge or user).

### 3. Tie feedback to the request

```mermaid
sequenceDiagram
    participant U as User
    participant A as Atlas API
    participant L as Event log
    A-->>U: answer + request_id req-7f3a
    U->>A: POST /v1/feedback, req-7f3a, rating down
    A->>A: owner check: someone else's id gets 404
    A->>L: score: thumbs, failed, source user
```

A rating without a request id can't be joined to the answer, its checks or its trace. The owner check is [Day 83](../Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md)'s rule. Asking the same question again within two minutes is **implicit feedback**, a thumbs-down nobody clicked. Few users rate, so feedback confirms what the checks find rather than finding it first.

### 4. Alerts people don't ignore

| Rule | Fires when | Window | Min samples | For | Severity |
|---|---|---|---|---|---|
| `online_quality` | pass rate < 0.95 | 30 min | 100 | 10 min | page |
| `latency_p95` | p95 > 4,000 ms | 5 min | 25 | 10 min | page |
| `spend` | $ per request > 0.0005 | 30 min | 100 | 10 min | ticket |
| `thumbs_down` | thumbs-down share > 10% | 30 min | 30 ratings | 10 min | ticket |

Each rule runs once a minute over its window, with two guards against noise. With fewer than **min samples**, it stays quiet: 3 bad answers out of 20 could be luck. And it fires only if every check **for** the last N minutes breached, so one bad minute can't page.

> **Watch out:** Keep a percentile rule's window shorter than its "for" span. In a 30-minute p95 window, two slow minutes stay in view for 29 checks, so they page anyway.

### 5. Turn logged requests into cases and a replay set

```mermaid
flowchart TD
    F["Failed checks, judge fails, thumbs-down"] --> S["Dedupe; text scrubbed"]
    S --> R{"A person reviews"}
    R -->|"real failure"| C["New case in the next dataset version"]
    R -->|"noise"| X["Drop it"]
    C --> G["The CI gate runs it"]
    Q["Sampled logged questions, plus gold ones"] --> P["Replay set"]
    P -->|"re-sent before a change ships"| T["Staging"]
```

Each confirmed failure becomes a versioned case ([Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md)) that the next change must pass. Keep question text only where policy allows, scrubbed first ([Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)). The replay set meets a change with real traffic before users do; R5's `scripts/replay_traffic.py` sends a seeded mix at a set rate.

## When to use it

| Signal | Covers | Arrives | Says |
|---|---|---|---|
| Code checks | every request | seconds | this answer broke a rule |
| Sampled judge | 10% | minutes | this answer is wrong in a way code can't see |
| Thumbs | the few who click | hours | a user was unhappy |
| Input drift | every request | a day of data | the traffic changed, not that answers got worse |

Page on code checks and latency; route judge, thumbs and drift to tickets until you have the volume to trust them.

## Try it

```toy drift
{"title": "Have Atlas's questions changed?",
 "reference": [18, 21, 24, 26, 28, 30, 32, 34, 36, 38, 40, 43, 46, 49, 53, 58, 64, 72, 85, 110],
 "xLabel": "question length (tokens)",
 "shift": {"min": -20, "max": 40, "step": 2, "initial": 0},
 "scale": {"min": 0.8, "max": 1.6, "step": 0.05, "initial": 1},
 "bins": 5, "alertPsi": 0.2}
```

Grey bars are the reference, the lengths of 20 questions from last month (the widget's "training-time" data); coloured bars are this week's. **PSI** (population stability index) scores how far the two histograms differ: 0 means identical, and above 0.2 usually means a real shift. **KS** is the biggest gap between their running totals. Move the shift: at +8 tokens, about a pasted `orbit.toml` line or two per question, PSI passes 0.2. No answer key needed, but it only says the questions changed, so check whether the dataset still covers them.

## The code

```python
# script_id: day_086_monitoring_feedback/evaluate_alerts
# run: runs · standard library only
import math
from collections import namedtuple
from dataclasses import dataclass

@dataclass
class RequestEvent:  # stand-in: R5's RequestEvent has more fields
    ts: int  # the minute the request finished
    latency_ms: int
    cost_usd: float
    checks_ok: bool  # every online check passed
    thumbs_down: bool | None = None  # None: the user didn't rate it
AlertRule = namedtuple("AlertRule", [  # the fields of the rules table above
    "name", "metric", "op", "threshold",
    "window_min", "min_samples", "for_min", "severity"])

def mean(values):  # the mean (a share, for True/False), and the count
    return sum(values) / max(len(values), 1), len(values)
def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1], len(values)
METRICS = {  # name -> (value, sample count) over a window of events
    "online_pass_rate": lambda es: mean([e.checks_ok for e in es]),
    "p95_ms": lambda es: p95([e.latency_ms for e in es]),
    "usd_per_req": lambda es: mean([e.cost_usd for e in es]),
    "thumbs_down_rate": lambda es: mean(
        [e.thumbs_down for e in es if e.thumbs_down is not None])}

def check(rule, events, end):  # True, False, or None: too few samples
    window = [e for e in events if end - rule.window_min <= e.ts < end]
    value, n = METRICS[rule.metric](window)
    if n < rule.min_samples:
        return None
    return value > rule.threshold if rule.op == ">" else value < rule.threshold
def evaluate_alerts(events, rules, now):
    fired = []
    for rule in rules:
        checks = [check(rule, events, end)  # one check a minute
                  for end in range(now - rule.for_min + 1, now + 1)]
        print(f"{rule.name:<15} breached {checks.count(True):>2} of "
              f"{rule.for_min}, too few samples {checks.count(None):>2}")
        if checks.count(True) == rule.for_min:
            fired.append(f"{rule.severity}: {rule.name}")
    return fired
RULES = [
    AlertRule("online_quality", "online_pass_rate", "<", 0.95,
              30, 100, 10, "page"),
    AlertRule("latency_p95", "p95_ms", ">", 4000, 5, 25, 10, "page"),
    AlertRule("spend", "usd_per_req", ">", 0.0005, 30, 100, 10, "ticket"),
    AlertRule("thumbs_down", "thumbs_down_rate", ">", 0.10,
              30, 30, 10, "ticket")]
events = []  # stand-in: an hour of Atlas's ask traffic, 6 requests a minute
for minute in range(60):
    for i in range(6):
        stale = minute >= 30 and i in (0, 3)  # the bad re-index, minute 30
        events.append(RequestEvent(
            ts=minute, cost_usd=0.0004, checks_ok=not stale,
            latency_ms=9000 if minute == 55 else 1200 + 300 * i,
            thumbs_down=stale if i == 0 and minute % 5 == 0 else None))
print("fired:", evaluate_alerts(events, RULES, now=60))
```

```text
online_quality  breached 10 of 10, too few samples  0
latency_p95     breached  5 of 10, too few samples  0
spend           breached  0 of 10, too few samples  0
thumbs_down     breached  0 of 10, too few samples 10
fired: ['page: online_quality']
```

Only quality pages: two answers in six fail a check, while p95 sits at 2,700 ms and cost at $0.0004. The slow minute 55 breaches 5 of 10 checks and never pages, and thumbs-down sees 6 ratings per window, too few to speak. R5's `evaluate_alerts()`, in `atlas/monitoring.py` in [the R5 folder](../../releases/r5/), reads the event log, adds baselines, and has the same `for_min` span.

## Quick check

```toy quiz
{"questions": [
  {"q": "After a re-index, a RAG assistant's latency, error rate and cost per request all look normal, but users say answers got worse. Which signal would have caught it first?",
   "options": ["A p95 latency alert", "A code check on every answer, such as 'names only the question's version'", "A weekly read of thumbs-down comments"],
   "answer": 1, "why": "A wrong answer returns 200 just as fast. Only a check on the answer itself sees it, and code checks run on every request within seconds."},
  {"q": "A p95 latency alert pages the on-call three times a night, and each time the graph is normal again within a minute. What's the best fix?",
   "options": ["Raise the threshold until it stops", "Fire only after 10 minutes of breaches in a row, with a window shorter than 10 minutes", "Delete the rule"],
   "answer": 1, "why": "One slow minute isn't an incident. A 'for' span longer than the window means a short blip can never page, while a lasting slowdown still does."},
  {"q": "At 3 a.m. a support bot's thumbs-down share jumps from 5% to 60%, on 5 ratings. Should it page someone?",
   "options": ["Yes: 60% is far above normal", "No: 5 ratings is below any sensible minimum sample size", "Only if latency is also high"],
   "answer": 1, "why": "Three unhappy users out of five could be chance. A minimum sample size keeps small numbers from waking people."}
]}
```

<details><summary>Go deeper: baselines, and how noisy small samples are</summary>

A fixed threshold ignores the clock. Atlas's pass rate and latency differ at 3 a.m. and at noon, because the users and their questions differ. R5's rules can compare with a **baseline** instead: the same window one day earlier (`baseline_days=1`). Its latency rule fires when p95 is over 1.5 times yesterday's, and its thumbs-down rule when the share has doubled. The baseline needs its own minimum samples, or a quiet yesterday makes today look alarming.

How small is too small? With 3 failures out of 20, the observed rate is 15%. The true rate behind it could be anywhere from about 5% to 36%. That range is a 95% Wilson interval, a standard error bar for a rate; the [eval metrics primer](../../Appendix_Primers/A12_eval_metrics_basics.md) covers the idea. At 30 out of 200, the same 15% narrows to about 11% to 21%. That is why a minimum sample size comes before any threshold.

</details>

## Next

Alerts fire after a change has already reached users; [Day 87: Shipping Changes Safely](../Day_087_shipping_changes_safely/shipping_changes_safely.md) gates each change with evals and a canary on replayed traffic first.
