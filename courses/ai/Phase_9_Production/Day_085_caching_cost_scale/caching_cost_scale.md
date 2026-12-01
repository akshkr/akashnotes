# Caching & Cost Optimization at Scale

The same Atlas answer costs ten times more on gpt-6.1-terra than on gpt-6-luna. Many questions are old ones
in new words, and each one pays for a fresh call. At thousands of questions a day, the cheapest call is the
one you skip, and the next cheapest goes to the small model.

## The big picture

```mermaid
flowchart TD
    Q["Question"] --> C{"Cached answer for this tenant and version, similarity at least 0.95?"}
    C -->|"hit: no model call"| A["Answer"]
    C -->|"miss"| L["gpt-6-luna answers"]
    L --> K{"Passes the check?"}
    K -->|"yes"| W["Store in the cache"]
    K -->|"no: escalate"| T["gpt-6.1-terra answers"]
    T -->|"if it passes"| W
    T -->|"fails: answer, not stored"| A
    W --> A
```

Two levers remove cost. A **semantic cache** stores past answers and reuses one when a new question means
nearly the same thing. "Nearly" is the **similarity threshold**: the lowest cosine score (from
[Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md)) that counts as a match. On a miss, the cheap
model answers first, and **escalation** sends the question to the strong model only when a code check fails.

This isn't the provider's prompt caching from
[Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md). That
discounts a repeated prompt prefix, but the call still runs and you still pay for its output. A semantic
cache skips the call.

> **Coming from Software Engineering?** It's cache-aside with fuzzy keys: two requests share an entry when
> their meaning is close, not when their bytes match. So the hard part is correctness, not speed.

## How it works

### 1. Find where the money goes

Price one `ask` call by hand: 2,400 input tokens, of which 1,100 are a prompt-cached prefix, and 300 output
tokens (illustrative). Prices are per 1M tokens, as of 2026-11;
[verify](https://developers.openai.com/api/docs/pricing).

| Answered by | Sum | Cost |
|---|---|---|
| `gpt-6-luna` | 1,300 × $0.10 + 1,100 × $0.01 + 300 × $0.50 | $0.00029 |
| `gpt-6.1-terra` | 1,300 × $1.00 + 1,100 × $0.05 + 300 × $5.00 | $0.0029 |
| Luna, then Terra (escalated) | both of the above | $0.0031 |
| A cache hit | embed about 15 tokens with `text-embedding-3-small` at $0.02 | under $0.000001 |

The model choice moves the price tenfold, and a hit costs almost nothing. An escalated request costs more
than Terra alone, yet Luna is so cheap that routing beats all-Terra until about 9 in 10 misses
escalate.

### 2. Set the threshold, and see a wrong hit

Acme asked "How do I change the heartbeat interval in Orbit 3.x?" The cached answer is "Set
`heartbeat_seconds` in `orbit.toml`". Two new questions arrive:

| New question | Cosine with the cached one | At 0.95 | At 0.98 |
|---|---|---|---|
| The same, reworded ("How can I…") | 0.96 | hit, right | miss |
| The same words, but Orbit 2.x | 0.99 | **hit, wrong** | **hit, wrong** |

Orbit 2.x has no heartbeat setting: workers always send one at a tenth of `ORBIT_LEASE`. It's
[Day 44](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md)'s
`wrong_version` failure, now served from the cache in an instant. The 2.x question differs by one
character, so it scores higher than the true paraphrase. Raising the threshold drops the good hit first, so
no threshold keeps the paraphrase and blocks the 2.x twin.

### 3. Scope the key by tenant and version

Similarity is compared only inside one **scope**, a key whose every part must match exactly:

```text
t:acme:cache:idx=2026-11-01:prompt=ask-v4:model=gpt-6-luna:orbit=3.x
t:acme:cache:idx=2026-11-01:prompt=ask-v4:model=gpt-6-luna:orbit=2.x
t:zephyr:cache:idx=2026-11-01:prompt=ask-v4:model=gpt-6-luna:orbit=3.x
```

The tenant prefix comes from
[Day 83](../Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md)'s `tenant_key()`, so Zephyr never
gets Acme's answer. The Orbit version sends the 2.x question to an empty scope: a miss, not a wrong hit.
Bumping the index, prompt or model strands old entries at once. Erasing a tenant drops every key that
starts with `t:acme:`. Skip the cache for follow-ups, which depend on the conversation, and for steps with
side effects.

> **Watch out:** Store only answers that passed your checks. One bad answer in the cache reaches every user
> in its scope until the entry expires.

### 4. Route cheap first, escalate on a failed check

```mermaid
sequenceDiagram
    participant A as Atlas
    participant L as gpt-6-luna
    participant T as gpt-6.1-terra
    A->>L: Orbit 2.x heartbeat question
    L-->>A: "I don't know", no citation
    Note over A: check fails: model unsure
    A->>T: the same question
    T-->>A: no setting, a tenth of ORBIT_LEASE
    Note over A: store under orbit=2.x
```

The check is plain code: does the answer cite a doc, and does it avoid "I don't know"? Rules can also skip
Luna: R5's `choose_model()` sends "why" and multi-part questions straight to Terra. The user waits for both
calls on an escalation, so p95 latency rises with the escalation rate. If 20% of misses escalate
(illustrative), a miss averages $0.00029 + 0.2 × $0.0029 ≈ $0.00087, about 30% of all-Terra. Before you
trust a router, compare its pass rate, cost and p95 with all-Luna and all-Terra on your eval set.

### 5. Report cost per tenant, and guard the budget

One day, grouped by tenant (illustrative counts, costs worked from step 1):

| Tenant | Questions | Cache hits | Escalated | Spend | Daily budget |
|---|---|---|---|---|---|
| acme | 2,000 | 600 | 280 | $1.21 | $1.50: **81%, alert** |
| zephyr | 1,200 | 300 | 90 | $0.52 | $1.50: 35% |
| demo | 800 | 240 | 0 | $0.16 | $0.50: 33% |

Acme's 280 escalations are a fifth of its misses but two-thirds of its spend. The guard alerts at 80% of a
tenant's daily dollar budget. Day 83's token quota can't see this, because it counts a Terra token the same
as a Luna token. Run the guard as a scheduled job
([Day 78](../Day_078_async_jobs/async_jobs.md)), and credit each lever on its own: hits, cached prefix
tokens, and Luna calls that passed.

## When to use it

| Lever | What it saves | Main risk |
|---|---|---|
| Prompt caching (Day 18) | 90% or more of the input price on a repeated prefix; every call still runs | Low |
| Semantic cache | The whole call, for a repeat in new words | A wrong answer served with confidence |
| Routing with escalation | The strong model's price, when the cheap answer passes | Slower and dearer escalations; quality drops nobody measured |

A semantic cache pays only when questions repeat. Count repeats in your logs before you build one.

## The code

The whole flow on the heartbeat example, run twice: without the Orbit version in the scope, then with it.

```python
# script_id: day_085_caching_cost_scale/cache_and_route
# run: runs · uv add numpy
import numpy as np

THRESHOLD = 0.95  # demo value; pick yours from labelled pairs (Go deeper)
CHEAP, STRONG = "gpt-6-luna", "gpt-6.1-terra"
NEW = "How do I change the heartbeat interval in Orbit 3.x?"
REWORDED = "How can I change the heartbeat interval on Orbit 3.x?"
OLD = "How do I change the heartbeat interval in Orbit 2.x?"

# stand-in: D23 embeds with a real model; these vectors are typed in
VECTORS = {NEW: [0.60, 0.80, 0.00], REWORDED: [0.80, 0.60, 0.00],
           OLD: [0.64, 0.76, 0.12]}

# stand-in models: canned (text, cited doc); D28 builds the real ask()
FIX_3X = ("Set heartbeat_seconds in orbit.toml", "configuration-reference")
LUNA = {NEW: FIX_3X, REWORDED: FIX_3X, OLD: ("I don't know", None)}
TERRA = {OLD: ("No setting: a tenth of ORBIT_LEASE", "leases-and-heartbeats")}

def embed(question):
    v = np.array(VECTORS[question])
    return v / np.linalg.norm(v)  # unit length, so a dot product is the cosine

def lookup(cache, scope, question):
    sims = [(float(vector @ embed(question)), answer)
            for s, vector, answer in cache if s == scope]
    sim, answer = max(sims, key=lambda pair: pair[0], default=(0.0, None))
    return (sim, answer) if sim >= THRESHOLD else (sim, None)

def needs_escalation(answer):  # D44-style code checks: no model call
    text, doc = answer
    if "don't know" in text:
        return "model unsure"
    return None if doc else "no citation"

def answer_routed(question):
    answer = LUNA[question]  # the cheap model goes first
    reason = needs_escalation(answer)
    if reason is None:
        return answer, CHEAP
    print(f"{'':14}{CHEAP} failed a check ({reason}): escalate")
    return TERRA[question], STRONG

for versioned in (False, True):
    print("Orbit version in the scope:", versioned)
    cache = []  # (scope, vector, answer)
    for tenant, q in [("acme", NEW), ("acme", REWORDED),
                      ("acme", OLD), ("zephyr", REWORDED)]:
        version = "2.x" if "2.x" in q else "3.x"  # D44's rule, compacted
        scope = f"t:{tenant}:cache"  # D83's tenant key
        if versioned:
            scope += f":orbit={version}"
        sim, answer = lookup(cache, scope, q)
        if answer:
            result = f"hit {sim:.2f}  cache"
        else:
            answer, model = answer_routed(q)
            result = f"miss      {model}"
            if needs_escalation(answer) is None:  # store only checked answers
                cache.append((scope, embed(q), answer))  # cache-aside
        print(f"  {tenant:6} {version}  {result:23} {answer[0]}")
```

```text
Orbit version in the scope: False
  acme   3.x  miss      gpt-6-luna    Set heartbeat_seconds in orbit.toml
  acme   3.x  hit 0.96  cache         Set heartbeat_seconds in orbit.toml
  acme   2.x  hit 0.99  cache         Set heartbeat_seconds in orbit.toml
  zephyr 3.x  miss      gpt-6-luna    Set heartbeat_seconds in orbit.toml
Orbit version in the scope: True
  acme   3.x  miss      gpt-6-luna    Set heartbeat_seconds in orbit.toml
  acme   3.x  hit 0.96  cache         Set heartbeat_seconds in orbit.toml
              gpt-6-luna failed a check (model unsure): escalate
  acme   2.x  miss      gpt-6.1-terra No setting: a tenth of ORBIT_LEASE
  zephyr 3.x  miss      gpt-6-luna    Set heartbeat_seconds in orbit.toml
```

In the first run, the 2.x user is told to edit a setting their version doesn't have. With the version in the
scope, that question misses, Luna admits it doesn't know, and Terra answers. Zephyr misses both times: the
tenant prefix keeps Acme's entries out of reach. The R5 release's `atlas/cache.py` and
`atlas/model_router.py` hold the full versions: `SemanticCache`, `cache_scope()`, `cached_ask()` (which adds
the version) and `answer_routed()`.

## Quick check

```toy quiz
{"questions": [
  {"q": "After you add a semantic cache, Orbit 2.x users start getting advice to edit orbit.toml, a file 2.x doesn't read. What's the most likely cause?",
   "options": ["The similarity threshold is a little too low", "The cache scope leaves out the Orbit version, so 2.x questions match cached 3.x answers", "The provider's prompt cache served a stale prefix"],
   "answer": 1, "why": "A 2.x question and its 3.x twin differ by one character, so they score higher than many true paraphrases. Raising the threshold drops good hits first; an exact version in the scope sends the 2.x question to its own entries."},
  {"q": "Your call logs show cached_tokens on nearly every request, yet cost per request has barely moved. A teammate says 'we already cache'. What's missing?",
   "options": ["Nothing: prompt caching already skips repeated calls", "A cache of whole answers: prompt caching only discounts the repeated prefix, and every call still runs and pays for its output", "A longer TTL on the prompt cache"],
   "answer": 1, "why": "The provider caches the prompt prefix; you cache whole answers. Only an answer cache skips the call."},
  {"q": "Your router tries a cheap model first and escalates to a strong one when a check fails. A prompt change lifts the escalation rate from 15% to 60%. What happens to cost and latency?",
   "options": ["Both fall, because more questions get the better model", "Both rise: each escalated request pays for and waits on two calls", "Cost rises, but latency stays the same"],
   "answer": 1, "why": "An escalation runs the cheap call and then the strong one, so cost and wait both grow with the escalation rate, and the saving over always using the strong model shrinks."}
]}
```

<details><summary>Go deeper: picking a real threshold</summary>

The 0.95 above is a demo value. A real threshold belongs to your embedding model and your questions, so
measure it. Build two labelled sets. **Paraphrases** should hit: take questions from
`eval/qa_gold.jsonl` and reword them as a user would. **Near-misses** must not hit: pairs that look alike
but need different answers, such as ORB-1101 and ORB-1102, or `lease_seconds` and `heartbeat_seconds`.

Embed both sides of every pair once, then sweep thresholds from 0.50 to 0.95. At each one, count the
**hit rate** (paraphrases that hit) and the **false-hit rate** (near-misses that hit). Choose how many
wrong answers you can accept; for config advice, that's zero. Then take the lowest threshold that meets it,
because lower means more hits.

Exact parts of a question go in the scope, as the version did. R5's `key_terms()` also pulls out error
codes and config keys, and allows a hit only when both questions name the same ones. With that guard, the
threshold has to separate only look-alikes with no exact term, like "Redis broker" and "SQS broker".

Small sets mislead. With 15 near-misses and none hitting, the true false-hit rate could still be as high as
3 in 15, or 20%. Grow the sets from real traffic: questions users reword after a thumbs-down are the best
near-misses you'll find.

</details>

## Next

You can now cut the bill, but you can't yet see whether answers stay good in live traffic; that's
[Day 86: Monitoring, Online Evals & Feedback Loops](../Day_086_monitoring_feedback/monitoring_feedback.md).
