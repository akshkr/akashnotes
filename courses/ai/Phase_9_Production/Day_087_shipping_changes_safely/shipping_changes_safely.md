# Shipping Changes Safely

Prompt v4 went to every Atlas user at once and quietly dropped citations. It said "be concise, cite at most 2
docs", passed the offline gate, and then multi-hop answers lost a doc they needed. Nothing crashed, and rolling
back took a 20-minute redeploy.

## The big picture

```mermaid
flowchart TD
    PR["PR: prompt ask v4"] -->|"offline eval gate passes"| Z["In prod, flag at 0%"]
    Z -->|"turn on for 10%"| C["Canary: 10% of users get v4"]
    C -->|"guards hold, enough requests"| R["Ramp: 25%, 50%, 100%"]
    R -->|"bakes for a day"| P["Pin v4, delete the flag"]
    C -->|"a guard breaks"| B["Rollback: flag to 0%"]
    R -->|"a guard breaks"| B
    B -->|"fix, try again"| PR
```

A prompt or model change is a deploy, so it gets a deploy's safety rails. A **feature flag** is a setting the
app reads while it runs, which picks the version each request gets. A **canary** is a small slice of users who
get the new version first. A **guard metric** is a number the candidate must not make worse, such as citation
rate or p95 latency.

> **Coming from Software Engineering?** It's a canary deploy for config. The new part: a bad prompt rarely
> throws an error. It drifts on a quality number, so the canary must watch quality, not only errors.

## How it works

### 1. Put the version behind a flag

[Day 21](../../Phase_2_Building_with_LLM_APIs/Day_021_prompts_as_code/prompts_as_code.md) gave every prompt a
version and pinned its model. A release file says which versions run, and which canary is live:

```toml
[prompts]
ask = "v3"            # the pin: what everyone runs
[models]
ask = "gpt-6-luna"
[[canaries]]
flag = "prompt.ask"   # "<prompt|model>.<name>"
control = "v3"        # must equal the pin
candidate = "v4"
pct = 10              # share of users who get v4
unit = "user"         # bucket by user: sticky for a whole chat
```

The app re-reads this file while it runs. Raising `pct` is a reviewed one-line PR, with no rebuild. The
**control** is what everyone else runs; the **candidate** is the change on trial.

### 2. Bucket each user with a stable hash

Hash the flag name and the user id into a **bucket** from 0 to 99. A user whose bucket is below `pct` gets
the candidate. These are real buckets for `prompt.ask`:

| User | Bucket | At 10% | At 25% |
|---|---|---|---|
| `acme-u3` | 4 | v4 | v4 |
| `zephyr-u9` | 8 | v4 | v4 |
| `demo-u1` | 12 | v3 | v4 |
| `acme-u1` | 60 | v3 | v3 |

Every replica computes the same bucket for `acme-u3` on every request, so a chat never flips between versions.
Ramping only raises the threshold: everyone who had v4 at 10% keeps it at 25%, and `demo-u1` joins them.

> **Watch out:** Python's built-in `hash()` is salted per process, so `hash(user_id) % 100` puts one user in a
> different bucket on each worker; use `hashlib`. Hash the flag name, or every experiment gets the same 10% of
> users, but never `pct`, or each ramp reshuffles who has v4.

### 3. Watch the canary on replayed traffic

[Day 86](../Day_086_monitoring_feedback/monitoring_feedback.md) replays logged and gold questions against the
API, spread over many users, so about 10% of the requests land in the canary. Only gold questions list the docs a right answer
must cite. So the **citation rate**, the share of answers that cite every doc they need, comes from gold
questions alone; live traffic can't show a missing doc. The gate compares canary and control on the gold
replay (illustrative numbers):

| Window | Variant | Gold requests | Citation rate | Errors | p95 |
|---|---|---|---|---|---|
| First hour | v3 control | 178 | 95.5% | 0.6% | 1,094 ms |
| First hour | v4 canary | 22 | 86.4% | 4.5% | 731 ms |
| By noon | v3 control | 1,079 | 96.7% | 1.3% | 1,103 ms |
| By noon | v4 canary | 121 | 78.5% | 1.7% | 817 ms |

In the first hour, one timeout in 22 requests is 4.5 points of error rate, so the gate holds until the canary
has 50 requests. By noon the drop is real: 18 points of citations. v4 is faster and its errors are flat, so a
dashboard of latency and errors would have promoted it. Only a quality guard catches what this change breaks.

**Shadow traffic** copies requests to the candidate while users see only the control, which suits risky
changes. An **A/B test** picks the better of two safe versions, and its statistics are past this course.

### 4. Roll back in seconds

| What broke | Undo it by | Takes |
|---|---|---|
| A prompt or model change | setting `pct` to 0, with no review wait | seconds: each replica re-reads the file |
| A code change | redeploying the previous image ([Day 82](../Day_082_containerize_deploy/containerize_deploy.md)) | minutes |
| The flag system itself | redeploying the previous image | minutes |

Keep v3 loadable until v4 has baked. Put the prompt version and model in
[Day 85](../Day_085_caching_cost_scale/caching_cost_scale.md)'s cache key, or v3 users get v4's cached answers
after the rollback.

### 5. Scale it up: the migration playbook

OpenAI lists `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` as shutting down on 2027-01-14, with
`gpt-6-luna` as the replacement (as of 2026-11; verify on the
[deprecations page](https://developers.openai.com/api/docs/deprecations)). Day 21 drilled one prompt on one
model. At scale, a model ID hides in routes, judges, fallbacks and routers, so a **migration playbook** is a
file in the repo: phases, each with an exit rule.

| Phase | Done when |
|---|---|
| 1. Inventory | every use of the old ID is listed: routes, judges, fallbacks ([Day 84](../Day_084_reliability_fallbacks/reliability_fallbacks.md)), the router |
| 2. Offline evals | the full suite ([Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)) shows no guard drop; a changed judge is re-checked against human labels ([Day 46](../../Phase_5_Evaluation_and_Observability/Day_046_judge_validation/judge_validation.md)) |
| 3. Capacity and cost | peak tokens per minute fit the new model's rate limit with room to spare; a person signs off the cost per request |
| 4. Canary each route | the gate promotes at every ramp step, and each step bakes for at least a business day |
| 5. Clean up | the old ID is gone from code, config, judges and fallbacks; the flags are deleted |

Each route moves behind its own `model.<route>` flag, so one bad route rolls back alone.

## The code

The flag is the bucket function. The gate compares canary and control on three guards and waits for 50
canary requests before it decides. The windows are typed in from the table above, plus a fixed v5.

```python
# script_id: day_087_shipping_changes_safely/flag_and_gate
# run: runs · standard library only
import hashlib

FLAG = "prompt.ask"  # release.toml: v4 is the candidate, v3 the control


def bucket(unit_id: str, flag: str) -> int:
    """0-99, the same in every process (built-in hash() is not)."""
    digest = hashlib.sha256(f"{flag}:{unit_id}".encode()).hexdigest()
    return int(digest[:8], 16) % 100


for user in ["acme-u1", "acme-u3", "zephyr-u1", "zephyr-u9", "demo-u1"]:
    b = bucket(user, FLAG)
    print(f"{user:10} bucket {b:2} ->", "v4" if b < 10 else "v3")

users = [f"user-{i}" for i in range(10_000)]
at_10 = {u for u in users if bucket(u, FLAG) < 10}
at_25 = {u for u in users if bucket(u, FLAG) < 25}
print(f"share at 10%: {len(at_10) / len(users):.1%};",
      f"all still on v4 at 25%: {at_10 <= at_25}\n")

LOWER_IS_BETTER = {"error_rate", "p95_ms"}
GUARDS = {"citation_rate": 0.05, "error_rate": 0.02, "p95_ms": 0.20}
MIN_SAMPLES = 50  # fewer canary requests than this: wait, don't decide


def worse_by(metric: str, control: dict, canary: dict) -> float:
    a, b = control[metric], canary[metric]
    change = b - a if metric.endswith("_rate") else (b - a) / a
    return change if metric in LOWER_IS_BETTER else -change


def canary_gate(control: dict, canary: dict) -> str:
    breached = []
    for metric, limit in GUARDS.items():
        worse = worse_by(metric, control, canary)
        if worse > limit:
            size = f"{worse * 100:.1f} pts"  # rates: percentage points
            if metric == "p95_ms":
                size = f"{worse:.0%}"  # latency: relative to control
            breached.append(f"{metric} {size} worse")
    if canary["n"] < MIN_SAMPLES:
        return f"HOLD, n={canary['n']}: " + "; ".join(breached)
    if breached:
        return "ROLLBACK: " + "; ".join(breached)
    return "PROMOTE"


# stand-in: Day 86's gold replay per variant (n, cites, errors, p95 ms)
WINDOWS = {
    "v4, first hour": ((178, 0.955, 0.006, 1094), (22, 0.864, 0.045, 731)),
    "v4, by noon": ((1079, 0.967, 0.013, 1103), (121, 0.785, 0.017, 817)),
    "v5, by noon": ((1085, 0.965, 0.012, 1098), (115, 0.957, 0.017, 1150)),
}
KEYS = ["n", "citation_rate", "error_rate", "p95_ms"]
for name, (control, canary) in WINDOWS.items():
    verdict = canary_gate(dict(zip(KEYS, control)), dict(zip(KEYS, canary)))
    print(f"{name:15} {verdict}")
```

```text
acme-u1    bucket 60 -> v3
acme-u3    bucket  4 -> v4
zephyr-u1  bucket 44 -> v3
zephyr-u9  bucket  8 -> v4
demo-u1    bucket 12 -> v3
share at 10%: 9.6%; all still on v4 at 25%: True

v4, first hour  HOLD, n=22: citation_rate 9.1 pts worse; error_rate 3.9 pts worse
v4, by noon     ROLLBACK: citation_rate 18.2 pts worse
v5, by noon     PROMOTE
```

The first hour breaks two guards but holds: 22 requests are too few to tell noise from harm. By noon the
citation guard alone rolls v4 back, and v5 passes all three, with latency 5% slower, inside its 20% limit.

## Quick check

```toy quiz
{"questions": [
  {"q": "During a 10% canary of a new prompt, users say their chat answers switch style from one message to the next. The app buckets with hash(user_id) % 100 and runs four worker processes. What's the likely cause?",
   "options": ["The canary percentage is too high", "Python salts hash() per process, so each worker puts the user in a different bucket", "The model is non-deterministic at temperature 0"],
   "answer": 1, "why": "Built-in str hashes change with each process's random seed. A hashlib digest of the flag name and user id gives the same bucket on every worker, so a user stays on one version."},
  {"q": "A prompt canary has served 20 requests. Its pass rate is 85% against the control's 95% on 180 requests. The gate needs 50 canary requests per guard. What should it do?",
   "options": ["Roll back now: 10 points is a big drop", "Hold and collect more requests", "Promote: 85% is still a good score"],
   "answer": 1, "why": "At 20 requests one answer moves the rate by 5 points, so a 10-point gap can be luck. Holding costs little, since only 10% of users see the candidate."},
  {"q": "A team migrates its answer model and its LLM judge to new models on the same day. Eval scores rise 6 points. What should they check first?",
   "options": ["Nothing: the new model is better", "Whether the new judge agrees with human labels as well as the old one did", "Whether the eval suite has enough cases"],
   "answer": 1, "why": "A new judge can be more lenient, which inflates every score. Re-check it against human labels, or keep the old judge while the answer model changes."}
]}
```

<details><summary>Go deeper: ramp schedules and bake time</summary>

A common ramp is 5% or 10%, then 25%, 50% and 100%. The first step catches gross regressions on few users;
later steps catch rarer kinds of question. Each step needs enough requests for the gate, so a quiet route
ramps slowly. Replaying traffic on staging first gives the gate numbers before any user sees the change.

**Bake time** is how long a step runs before the next one. Hold long enough to cover the traffic that
matters: Atlas's tenants work in different time zones, so a canary started at 2 a.m. sees only one of them.
Before 100%, a full business day is a safe floor.

Check that canary and control see the same mix. If the canary happens to get more short demo questions, it
looks better than it is. Bucketing by user, not by tenant, keeps the mix close; slicing the stats by tenant
and route shows when it isn't.

Once the gate has a track record, let a rollback decision set `pct` to 0 and page the owner on its own. Keep
promotion a person's call.

</details>

## Next

Atlas can now ship a change and take it back, but some failures come with no deploy at all; that's
[Day 88: Operating AI Systems: Incidents, Runbooks & Migrations](../Day_088_operating_ai_systems/operating_ai_systems.md).
