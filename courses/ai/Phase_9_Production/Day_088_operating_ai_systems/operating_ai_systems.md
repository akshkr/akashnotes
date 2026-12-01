# Operating AI Systems: Incidents, Runbooks & Migrations

At 02:10, Atlas's answers get worse and nothing turns red. A half-finished re-embed left 15 of Orbit's 45
docs out of the new index, so search finds fewer chunks and the model answers anyway. The person on call
needs a lever that works in seconds, and a page that says which one to pull.

## The big picture

```mermaid
flowchart TD
    B["Something breaks"] -->|"alert (Day 86)"| R["Runbook: which lever"]
    R -->|"one command"| K["Kill switch in a shared store"]
    K -->|"every replica obeys"| S["Users safe in seconds"]
    C["Something changes: a new embedding model"] -->|"dual-write, backfill, cutover"| M["Migration with no downtime"]
    M -.->|"the old index stays a lever"| K
```

Operating Atlas means two jobs. When something breaks, a **runbook** (a short, step-by-step page for one kind
of incident) names the lever, and a **kill switch** pulls it. A kill switch is a setting that turns a risky
part off, or a safer path on, without a deploy. When something changes on purpose, a **migration** moves
Atlas to the new version while the old one keeps serving.

> **Coming from Software Engineering?** A re-embed is a schema migration: expand (add the new table),
> migrate (fill it), contract (drop the old one), so readers never see a half-built state.

## How it works

### 1. Mitigate first, debug later

```mermaid
stateDiagram-v2
    [*] --> Detected: an alert fires or a user reports
    Detected --> Triaged: on-call acknowledges and sets severity
    Triaged --> Mitigated: pull the runbook's lever
    Mitigated --> Triaged: the lever didn't help
    Mitigated --> Resolved: root cause fixed, lever reverted
    Resolved --> Reviewed: blameless postmortem
    Reviewed --> [*]
```

**Mitigation** stops the harm, for example by pinning the old index. Resolution removes the cause once users
are safe, and a blameless **postmortem** writes up what failed in the systems, never who. At 02:10 the
on-call spent three hours debugging before anyone pulled a lever, the order this diagram forbids.

### 2. Name the incident

Most AI incidents are one of four kinds. Each has a signal that confirms it and a fast, reversible first
lever; the real fix belongs to an earlier day.

| Incident | Signal | First lever | The fix |
|---|---|---|---|
| Provider outage | errors up, circuit breaker open | `fallback force`, then `degrade on` | [Day 84](../Day_084_reliability_fallbacks/reliability_fallbacks.md) |
| Quality drop | online pass rate down, more requests with zero chunks | `index use v1`, or roll back the last flag | [Day 86](../Day_086_monitoring_feedback/monitoring_feedback.md), [Day 87](../Day_087_shipping_changes_safely/shipping_changes_safely.md) |
| Cost spike | one tenant's tokens per hour far above normal | `tenant cap acme 50000` | [Day 85](../Day_085_caching_cost_scale/caching_cost_scale.md) |
| Injection | guardrail hits up, odd tool calls | `approvals on` | [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) |

The 02:10 incident is a quality drop. It threw no errors: an empty search isn't an exception. That's why the
share of requests with zero chunks is worth an alert of its own.

### 3. A kill switch every replica sees

```mermaid
sequenceDiagram
    participant O as On-call
    participant S as Shared store (Redis)
    participant R1 as Replica 1
    participant R2 as Replica 2
    O->>S: set index_version = v1, with a reason
    R1->>S: next request: read the levers
    S-->>R1: index_version = v1
    R2->>S: next request: read the levers
    S-->>R2: index_version = v1
```

Atlas runs as several **replicas**, identical copies of the API behind a load balancer. The levers live in
one shared store, Redis from [Day 78](../Day_078_async_jobs/async_jobs.md), and every replica checks them
on each request. So one write changes every replica's next answer, and the audit log records who did it and why.

> **Watch out:** a kill switch in an environment variable only changes after a restart, and an edit in one
> container reaches one replica. The others keep serving the broken path while you think the fix is in.

### 4. Write the runbook

A runbook is written for someone tired, on their first rotation. Every step is a command to paste, not
"check the logs". Here is the shape of Atlas's quality-drop runbook:

```text
Runbook: quality drop (alert: online_quality)
Severity: SEV2 (high) if the pass rate is down 10+ points on 100+ samples
1. Acknowledge; post "Investigating Atlas answers" in #atlas-incidents
2. atlas_ops status                      any lever already set?
3. List what changed in 24 hours: index cutovers, prompt and model flags
4. Index changed: atlas_ops index use v1 --reason "INC-<n>"
5. Flag changed: roll that flag back (Day 87)
Verify: pass rate within 5 points of normal over the next 100 samples
Escalate: no recovery in 15 minutes: page the RAG owner
```

Link it from the alert itself, so the page that wakes someone opens at step 1.

### 5. Migrate the index with no downtime

You can't re-embed rows in place. Mid-job, a query from `text-embedding-3-large` meets rows from
`text-embedding-3-small`, and even at the same length (`dimensions=1536`) the scores mean nothing, with no
error. So the new model gets a new table:

```mermaid
flowchart TD
    E["1 Expand: create chunks_v2 beside v1"] --> D["2 Dual-write: new docs go to both"]
    D --> B["3 Backfill: re-embed old rows into v2"]
    B --> P{"4 Same ids and hashes in both?"}
    P -->|"no: rerun"| B
    P -->|yes| C["5 Cutover: flip the active pointer to v2"]
    C -->|"quality drops"| RB["Roll back: index use v1"]
    C -->|"bake window passes"| X["6 Contract: stop dual-writing, drop v1"]
```

Reads stay on v1 until the **cutover**, one atomic flip of a pointer. The **backfill** (copying old rows into
the new table) can rerun safely, because content-hash ids from [Day 26](../../Phase_3_RAG/Day_026_pgvector_search/pgvector_search.md)
let it skip rows already done. The 02:10 incident skipped step 4. Re-embedding all 45 docs costs under a cent
at $0.13 per 1M tokens (as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing)).

A model shutdown, like `gpt-4o`'s on 2027-01-14, is the same kind of planned change: it goes in the backlog
and through [Day 87](../Day_087_shipping_changes_safely/shipping_changes_safely.md)'s migration playbook,
not on the pager.

## The code

```python
# script_id: day_088_operating_ai_systems/shared_kill_switch
# run: runs · no installs (standard library only)
OVERRIDES_KEY = "ops:overrides"
AUDIT_KEY = "ops:audit"

# stand-in: a dict plays Redis (Day 78); every replica gets the same one
store = {OVERRIDES_KEY: {}, AUDIT_KEY: []}


def set_override(store, key, value, *, actor, reason):
    """The on-call's lever: one write, plus who and why."""
    if not reason:
        raise ValueError("every change needs a reason")
    store[OVERRIDES_KEY][key] = value
    store[AUDIT_KEY].append(f"{actor} set {key}={value}: {reason}")


def get_overrides(store):
    """Called on every request, so a change reaches every replica."""
    return dict(store[OVERRIDES_KEY])


class Replica:
    """One copy of the Atlas API; the load balancer spreads requests."""

    def __init__(self, name, env_index):
        self.name = name
        self.env_index = env_index  # ATLAS_INDEX_VERSION, read at startup

    def handle(self):
        levers = get_overrides(store)
        index = levers.get("index_version", self.env_index)
        return f"{self.name} searches index {index}"


replicas = [Replica(f"replica-{n}", "v2") for n in (1, 2, 3)]

print("Fix 1: restart replica-1 with ATLAS_INDEX_VERSION=v1")
replicas[0] = Replica("replica-1", "v1")
for replica in replicas:
    print("  " + replica.handle())

print("Fix 2: one write to the shared store")
set_override(store, "index_version", "v1", actor="oncall-you",
             reason="pass rate -15 after cutover, INC-42")
for replica in replicas:
    print("  " + replica.handle())
print("  audit: " + store[AUDIT_KEY][-1])
```

```text
Fix 1: restart replica-1 with ATLAS_INDEX_VERSION=v1
  replica-1 searches index v1
  replica-2 searches index v2
  replica-3 searches index v2
Fix 2: one write to the shared store
  replica-1 searches index v1
  replica-2 searches index v1
  replica-3 searches index v1
  audit: oncall-you set index_version=v1: pass rate -15 after cutover, INC-42
```

The first fix reaches one replica in three, so two thirds of users still get the broken index. The second
reaches all three on their next request. In [R5](../../releases/r5/), `get_overrides()` caches the read for
up to 5 seconds per replica, so 20 replicas make only 4 reads a second. The price is a lag: for up to 5
seconds after a flip, some requests still take the broken path, so wait that long before you judge a lever.

## Quick check

```toy quiz
{"questions": [
  {"q": "During a provider outage, the on-call sets FORCE_FALLBACK=1 in one API container and restarts it. Errors drop by only about a third. What's the likely cause?",
   "options": ["The fallback model is failing too", "Only one of three replicas got the setting; the others still call the failing provider", "The restart cleared the circuit breaker's state"],
   "answer": 1, "why": "An environment variable lives in one container. Levers belong in a shared store that every replica reads on each request."},
  {"q": "An AI app's online pass rate drops 15 points an hour after an index cutover. There are no errors. What should the on-call do first?",
   "options": ["Pin the previous index with the kill switch, then investigate", "Debug the new embeddings until the cause is found", "Wait for the error-rate alert to confirm it"],
   "answer": 0, "why": "Mitigate first, debug later: pinning the old index is fast and reversible, and it protects users while you find the cause."},
  {"q": "You're moving a RAG index from text-embedding-3-small to text-embedding-3-large. Why not re-embed the rows in place?",
   "options": ["The large model's API can't update existing rows", "Mid-job, queries embedded by one model meet rows from the other, and the scores mean nothing", "In-place updates are slower than a new table"],
   "answer": 1, "why": "Two models' vectors live in different spaces, even at the same length. A new table, a backfill and an atomic cutover keep every search on one model."}
]}
```

<details><summary>Go deeper: game days</summary>

A runbook nobody has followed is a guess. A **game day** is a planned practice incident on staging. You
inject a fault, such as forcing the primary model to return 503s. Then you follow the runbook against a
clock, as if it were real.

Measure two times. **Time to detect** runs from the fault to the first alert. **Time to recover** runs from
the fault until users are fine again. One drill gives one sample of each, which beats a guess.

The real value is what breaks. A missing Redis permission, a command that changed its flags, or a step that
says "check the dashboard" without naming the panel all surface on a quiet afternoon, not at 02:10. Write the
postmortem, and give each fix an owner and a date. Then
edit the runbook while the drill is fresh. R5's `scripts/game_day.py` runs such a drill on a simulated
clock, so a 10-minute incident replays in about a second.

</details>

## Next

Each lever works on its own but not yet together; [Day 89: Capstone R5, Part 1: Integrate & Harden](../Day_089_capstone_r5_integrate/capstone_r5_integrate.md)
wires them into one product behind auth, quotas and a streaming UI.
