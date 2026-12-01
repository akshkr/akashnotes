# Auth, Multi-Tenancy & Usage Quotas

Zephyr asked Atlas for its own lease_seconds and got Acme's private answer. Both companies had uploaded runbooks, and search ranked them together, so Acme's `lease_seconds = 900` landed in Zephyr's prompt. The same night, a script on the public demo key sent about 28,000 questions of 50,000 characters each and ran up $40.

## The big picture

```mermaid
flowchart TD
    R["Request with a Bearer key"] --> A{"Key valid? Scope held?"}
    A -->|"no"| D["401 or 403"]
    A -->|"yes"| P["Principal: tenant, plan, scopes"]
    P --> M{"Under the tenant's rate limit and quota?"}
    M -->|"no"| Q["429 with Retry-After"]
    M -->|"yes, tokens reserved"| S["Read only this tenant's stores"]
    S --> L["Model call"]
    L -->|"settle to real usage"| M2["Tenant's token counter"]
```

Every request answers three questions: who is calling, what may they see, and how much may they spend. A **tenant** is one customer whose data stays apart from everyone else's: Acme, Zephyr, or the shared demo key. The **principal** is what the key turns into: the caller's tenant, plan and scopes. A **quota** caps how many tokens one tenant may use per day.

> **Coming from Software Engineering?** Think of an apartment building: each flat has its own front-door key, mailbox and capped water meter. Losing one key means changing one lock, and no flat reads another's mail.

## How it works

### 1. Hash the key, then check its scope

An Atlas key looks like `atk_<key_id>_<secret>`, where the secret is 32 random bytes. The database never stores the key itself, only its SHA-256 hash. Zephyr's row looks like this:

| Column | Value |
|---|---|
| `key_id` | `7f3a9c21` (public half: safe in logs) |
| `tenant_id`, `plan` | `zephyr`, `free` |
| `scopes` | `ask investigate` |
| `key_hash` | SHA-256 of the whole key, 64 hex characters |
| `revoked` | empty |

On each request, the `key_id` finds the row. Hash the key that arrived and compare it with `hmac.compare_digest`, which takes the same time wherever two strings differ. Plain `==` can stop at the first wrong character. A leaked database dump holds no usable keys, and revoking one key leaves the rest alone. A fast hash is fine here because the secret is random; human passwords need a slow one such as argon2. A missing or wrong key gets 401. A key without the route's scope gets 403, like Zephyr's key on the `triage` route. These scopes name the routes a customer's key may call. [Day 74](../../Phase_8_Safety_and_Security/Day_074_least_privilege_mcp_security/least_privilege_mcp_security.md)'s tool scopes, like `tracker:label`, are a second layer: what an agent role's token may do.

### 2. Key every store by tenant

The index is one store of many. Walk this checklist for every feature that saves data:

| Store | Key or filter | Leak if you forget it |
|---|---|---|
| Index rows | a `tenant` column, filtered before ranking ([Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md)) | Acme's runbook in Zephyr's prompt |
| Answer cache, agent memory | `t:<tenant>:cache:…`, `t:<tenant>:mem:…` | Zephyr gets Acme's cached answer or saved note |
| Jobs, files, conversation ids | owner saved per id; wrong owner gets 404 | a guessed id downloads Acme's report |
| Rate and quota counters | `t:<tenant>:rpm:…`, `t:<tenant>:tokens:…` | one tenant spends another's budget |
| Logs, traces | `tenant_id` and `key_id`, never prompt text ([Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)) | support staff read another customer's prompts |

Build every storage key through one `tenant_key()` helper, so a single search finds every bypass. A foreign job id gets 404, since a 403 would confirm it's real ([Day 78](../../Phase_9_Production/Day_078_async_jobs/async_jobs.md) stores the jobs). To prove isolation, run every route as two tenants and assert that neither sees the other's rows.

> **Watch out:** Filtering the index isn't enough: every copy made from a tenant's text is a store too. A cached answer, a saved memory, an eval case built from a real question and a trace that kept the prompt all need the tenant in their key.

### 3. Reserve tokens, then settle

A **rate limit** caps requests per minute; a **token quota** caps tokens per day, which is what you pay for. You learn real usage only after the model answers, but you must decide before the call. So reserve the worst case, as [Day 67](../../Phase_7_Multi_Agent_Systems/Day_067_debate_multi_agent_ops/debate_multi_agent_ops.md) did for agent budgets, now per tenant per day. The worst case is the input plus the plan's output cap: 300 tokens on the demo plan, with a toy quota of 2,000 tokens a day.

| Request | Input | Reserved | Real usage | Day total after settle |
|---|---|---|---|---|
| 1 | 400 | 700 | 560 | 560 |
| 2 | 450 | 750 | 650 | 1,210 |
| 3 | 500 | 800 | none | rejected: 1,210 + 800 > 2,000 |

Request 3 is refused before it costs anything. Settle in a `finally` block, so failed and cancelled calls hand their tokens back.

### 4. One count for every replica

Atlas runs three replicas (copies of the API process), so the counter lives in Redis, not in memory. Two demo requests then arrive at once, each reserving 700 tokens:

```mermaid
sequenceDiagram
    participant A as Replica A
    participant B as Replica B
    participant R as Redis
    alt read, then write
        A->>R: GET counter
        B->>R: GET counter
        Note over A,B: both see 1,210, and 1,910 fits
        A->>R: INCRBY 700, now 1,910
        B->>R: INCRBY 700, now 2,610
    else one script
        A->>R: EVAL reserve 700, now 1,910
        B->>R: EVAL reserve 700
        R-->>B: -1, refused
    end
```

The check and the add must be one step. Redis runs a Lua script (a short program sent with `EVAL`) to the end before it serves any other command, so no replica can read in between. A `WATCH` transaction does the same job by retrying instead.

### 5. Cap the cost attacks

**Denial of wallet** is an attack that runs up your bill instead of crashing your service. It's OWASP's LLM10, Unbounded Consumption, and T11 in [Day 68](../../Phase_8_Safety_and_Security/Day_068_threat_modeling/threat_modeling.md)'s register. At about 4 characters a token, each of the hook's questions was about 12,500 tokens. With its answer, a call cost about $0.0014 on `gpt-6-luna`, and 28,000 calls made the $40 (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)). The demo plan caps each way in:

| Attack | Cap on the demo plan |
|---|---|
| 50,000-character questions | 500 input tokens; longer gets 413 (too large) before Redis or the model |
| "Write 10,000 words" | 300 output tokens |
| Asking for maximum reasoning | effort fixed at `none` |
| Many streams at once | one stream; the next gets 429 |
| Everyone shares the demo key | add a per-IP limit for demo traffic |

## The code

Start Redis first: run `docker compose up -d redis` with [`compose.yaml` in the R5 folder](../../releases/r5/solution/compose.yaml), or point `ATLAS_REDIS_URL` at your own. Two threads play two replicas, each with its own connection, and a barrier (it holds each thread until both arrive) makes them collide on purpose.

```python
# script_id: day_083_auth_multitenancy_quotas/token_quota
# run: needs service (Redis) · uv add "redis>=8.1"
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

from redis import Redis

URL = os.environ.get("ATLAS_REDIS_URL", "redis://localhost:6379/0")
LIMIT = 2_000  # demo plan: tokens per tenant per UTC day (toy value)
DAY = datetime.now(UTC).strftime("%Y-%m-%d")
KEY = f"t:demo:tokens:{DAY}"  # every key starts with t:<tenant>:

# Check and add as one step: Redis runs a script with nothing in between.
RESERVE = """
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
if used + tonumber(ARGV[1]) > tonumber(ARGV[2]) then return -1 end
local total = redis.call('INCRBY', KEYS[1], ARGV[1])
redis.call('EXPIRE', KEYS[1], 172800)
return total
"""

def naive_reserve(conn: Redis, est: int, together: Barrier) -> int:
    used = int(conn.get(KEY) or 0)  # 1. read
    together.wait()                 # the other replica reads the same total
    if used + est > LIMIT:          # 2. decide
        return -1
    return conn.incrby(KEY, est)    # 3. write

def atomic_reserve(conn: Redis, est: int, together: Barrier) -> int:
    together.wait()                 # both replicas send at the same moment
    return conn.eval(RESERVE, 1, KEY, est, LIMIT)

def race(reserve) -> list[int]:
    r.set(KEY, 1_210)               # requests 1 and 2 have already settled
    together = Barrier(2)
    with ThreadPoolExecutor(2) as replicas:  # two replicas, two connections
        calls = [replicas.submit(reserve, Redis.from_url(URL), 700, together)
                 for _ in range(2)]
    return [call.result() for call in calls]

r = Redis.from_url(URL, decode_responses=True)
for reserve in (naive_reserve, atomic_reserve):
    results = race(reserve)
    allowed = sum(1 for n in results if n != -1)
    print(f"{reserve.__name__}: allowed {allowed} of 2,",
          f"counter {r.get(KEY)} of {LIMIT}")

r.incrby(KEY, 450 - 700)            # settle: the call used 450, not 700
print("after settle: counter", r.get(KEY), "of", LIMIT)
```

```text
Output pending: filled from a recorded run.
```

Look for the naive line letting both replicas through and leaving the counter past 2,000, and the atomic line letting exactly one through. The settle line hands back the 250 tokens the call didn't use.

## Quick check

```toy quiz
{"questions": [
  {"q": "A multi-tenant RAG app filters its index by tenant, yet tenant Zephyr gets an answer quoting tenant Acme's runbook, an hour after Acme asked the same question. What's the likely cause?",
   "options": ["The index filter runs after ranking", "The answer cache is keyed by the question, not by tenant and question", "Zephyr's API key has too many scopes"],
   "answer": 1, "why": "A cached answer is a copy of Acme's data. Every store derived from tenant text needs the tenant in its key."},
  {"q": "Three API replicas check a tenant's token quota by reading the Redis counter, comparing it to the limit, then adding. In a burst, the tenant ends at 130% of its quota. Why?",
   "options": ["Redis lost some writes", "The replicas read the same total before any of them added, so all passed the check", "The check compares with > instead of >="],
   "answer": 1, "why": "Read, decide, write is three steps, and other replicas run in between. Make the check and the add one atomic step, such as a Lua script."},
  {"q": "An attacker steals a dump of your API key table. Which design leaves them with no usable keys?",
   "options": ["Each row holds only a SHA-256 hash of a long random key", "Keys are stored in plain text but rotated monthly", "Keys are encrypted with a secret kept in the same database"],
   "answer": 0, "why": "A hash of a random 32-byte secret can't be reversed or guessed, so the dump holds nothing to send. The server only needs to hash what arrives and compare."}
]}
```

<details><summary>Go deeper: the same reserve with WATCH instead of Lua</summary>

`WATCH` gives you optimistic locking: watch the counter, read it, then queue the add between `MULTI` and `EXEC`. If any other client changed the counter after your `WATCH`, Redis skips the whole transaction, and redis-py raises `WatchError`. Your code then reads again and retries.

Under light load, both approaches behave the same. Under a burst on one hot key, `WATCH` makes losers retry, while a Lua script runs once and never needs a retry. That's why rate limiters and quotas usually use a script.

Keep scripts short and limited to the keys they're given: while one runs, the whole Redis server waits.

</details>

## Next

Atlas now stops each tenant at its limit, but every request still fails when the provider does; [Day 84: Reliability: Backoff, Fallbacks & LLM Gateways](../../Phase_9_Production/Day_084_reliability_fallbacks/reliability_fallbacks.md) keeps answers flowing through outages.
