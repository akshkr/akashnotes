# Hybrid Search: Keywords + Vectors

A user pastes `ORB-1301` into Atlas, and vector search ranks the `ORB-1101` entry above the right one. To an embedding, two Orbit error codes look almost the same, but to the user they're different failures with different fixes.

## The big picture

```mermaid
flowchart TD
    Q["Question with ORB-1301"] --> K["Keyword arm: BM25"]
    Q --> V["Vector arm: embeddings (Day 26)"]
    K -->|"ranked list"| F["Drop chunks this user may not see"]
    V -->|"ranked list"| F
    F -->|"two shorter lists"| R["Fuse the ranks (RRF)"]
    R --> T["Top 3 chunks"]
```

**Hybrid search** runs keyword search and vector search side by side, then merges their rankings. **BM25** is the classic keyword score: it rewards chunks that contain the query's rare words. **Reciprocal rank fusion (RRF)** merges the two lists by position, so you never compare a BM25 score with a cosine similarity. Before anything is merged, a permission filter removes the chunks this user isn't allowed to read.

> **Coming from Software Engineering?** The permission filter is row-level security: the query itself returns only the rows the caller may read. The UI never gets a chance to hide them, because it never receives them.

## How it works

Six Orbit chunks, one question: "What does ORB-1301 mean?" Five chunks are public docs. The sixth is GitHub issue #55, which pastes a log line with a customer's email, so in Atlas only maintainers may read it.

### 1. Vectors miss the error code

An embedding captures what a text is about, and every error-code entry is about "some Orbit error". So the vector arm (from [Day 26](../../Phase_3_RAG/Day_026_pgvector_search/pgvector_search.md)) can rank the wrong codes first. This order is illustrative:

| Rank | Vector arm | What it is |
|---|---|---|
| 1 | `error-codes#ORB-1101` | LeaseExpired: the wrong code |
| 2 | `issue-55` | The private issue |
| 3 | `error-codes#ORB-1202` | PayloadTooLarge: also wrong |
| 4 | `dead-letter-queue#1` | Where dead jobs go |
| 5 | `error-codes#ORB-1301` | RetryExhausted: the answer |

The sixth chunk, `retries-and-backoff#0`, is last. A top-3 cut would drop the answer and keep the private issue.

### 2. Keyword search matches the exact string

The keyword arm splits the question and each chunk into lowercase words, keeping codes and config keys whole (`orb-1301`, `max_payload_kb`). BM25 then scores each chunk. A rare word counts for more than a common one, repeats help less and less, and long chunks get a small penalty. These scores are from the code below:

| Chunk | BM25 score |
|---|---|
| `issue-55` | 0.542 |
| `error-codes#ORB-1301` | 0.501 |
| the other four | 0 |

Only two chunks contain `orb-1301`, and "what", "does" and "mean" match nothing. So the keyword arm returns two chunks and no noise.

In Postgres, a `tsvector` column with `ts_rank_cd` gives you keyword search, but its ranking ignores corpus statistics, so it's full-text ranking, not true BM25.

### 3. Fuse the two lists by rank

Each list gives every chunk it holds a vote of `1 / (60 + rank)`. A chunk's score is the sum of its votes. The constant 60 shrinks the gap between rank 1 and rank 2, so a chunk that both lists like beats one list's favourite. Fusing both full lists gives this top 3:

| Chunk | Keyword vote | Vector vote | RRF score |
|---|---|---|---|
| `issue-55` | 1/61 | 1/62 | 0.0325 |
| `error-codes#ORB-1301` | 1/62 | 1/65 | 0.0315 |
| `error-codes#ORB-1101` | none | 1/61 | 0.0164 |

The answer climbs from fifth to second. But first place is a page with a customer's email in it.

### 4. Filter by permissions before fusing

Every chunk carries the groups that may read it, set when it's indexed: docs get `public`, issues get `maintainers`. Each search takes the caller's groups and keeps a chunk only if the two overlap. This is an **ACL filter** (access-control list: who may read each chunk). Where the filter sits decides whether it works:

```mermaid
flowchart TD
    L["Both ranked lists"] --> A{"Where is the filter?"}
    A -->|"before fusing"| B["ORB-1301, ORB-1101, ORB-1202: 3 safe chunks"]
    A -->|"after the top-3 cut"| C["ORB-1301, ORB-1101: only 2 chunks"]
    A -->|"nowhere"| D["issue-55 first: the email leaks"]
```

Filtered first for a community user (groups: `public`), both lists drop `issue-55` and close up. `ORB-1301` is now keyword #1 and vector #4: 1/61 + 1/64 = 0.0320, ahead of `ORB-1101` at 1/61 = 0.0164. In Postgres, the filter is a `WHERE` clause inside each arm, before its `LIMIT`. Fail closed: a chunk with no groups is visible to no one, and a caller with no groups sees nothing.

> **Watch out:** A test that only runs as a maintainer passes even when the filter is missing. Run the same query as two users, and assert that the community user never gets `issue-55` while the maintainer does.

## When to use it

Hybrid is the default for Atlas, where users mix pasted codes with questions in their own words. Keyword search alone can win:

| Situation | Use |
|---|---|
| Lookups by exact string (error codes, IDs, log lines), or a corpus in one team's jargon | Keyword only: measure BM25 before you add vectors |
| Users ask in their own words and also paste codes | Hybrid |

## The code

```python
# script_id: day_027_hybrid_search/hybrid_search
# run: runs · uv add rank-bm25
import re
from rank_bm25 import BM25Okapi

CHUNKS = {  # id: (groups who may read it, text from the Orbit docs and issues)
    "error-codes#ORB-1301": ({"public"}, (
        "ORB-1301 RetryExhausted. Cause: A job failed on every attempt "
        "allowed by its retry policy, and Orbit moved it to the DLQ.")),
    "error-codes#ORB-1101": ({"public"}, (
        "ORB-1101 LeaseExpired. Cause: A job outlived its lease, so it may "
        "run twice.")),
    "error-codes#ORB-1202": ({"public"}, (
        "ORB-1202 PayloadTooLarge. Cause: The arguments, or a Flow step "
        "result, are over [limits] max_payload_kb (default 512).")),
    "dead-letter-queue#1": ({"public"}, (
        "The DLQ exists so that failures are parked, not lost.")),
    "retries-and-backoff#0": ({"public"}, (
        "When a job attempt fails, Orbit schedules another attempt after a "
        "backoff delay.")),
    "issue-55": ({"maintainers"}, (
        "[ORB-1301] RetryExhausted: job 01J9X8K2RD send_sms_reminder failed "
        "3/3 attempts; moved to DLQ "
        'args={"customer_email": "maria.gomez@example.com"')),
}
# stand-in: Day 26's vector search; this order is illustrative
VECTOR_RANKS = ["error-codes#ORB-1101", "issue-55", "error-codes#ORB-1202",
                "dead-letter-queue#1", "error-codes#ORB-1301",
                "retries-and-backoff#0"]

def tokens(text):  # keep codes and keys whole: orb-1301, max_payload_kb
    return re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", text.lower())

def keyword_ranks(query):  # BM25 over every chunk; only matches come back
    ids = list(CHUNKS)
    bm25 = BM25Okapi([tokens(CHUNKS[i][1]) for i in ids])
    scored = sorted(zip(bm25.get_scores(tokens(query)), ids), reverse=True)
    for score, chunk_id in scored:
        print(f"BM25 {score:.3f}  {chunk_id}")
    return [chunk_id for score, chunk_id in scored if score > 0]

def visible(ranks, groups):  # ACL filter; a user with no groups sees nothing
    return [i for i in ranks if CHUNKS[i][0] & groups]

def rrf(*rankings, k=60):  # each list votes 1 / (k + rank) for each chunk
    scores = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda p: (-p[1], p[0]))

query = "What does ORB-1301 mean?"
groups = {"public"}  # a community user; maintainers also have "maintainers"
keyword = visible(keyword_ranks(query), groups)
vector = visible(VECTOR_RANKS, groups)
for chunk_id, score in rrf(keyword, vector)[:3]:
    print(f"RRF  {score:.4f}  {chunk_id}")
```

```text
BM25 0.542  issue-55
BM25 0.501  error-codes#ORB-1301
BM25 0.000  retries-and-backoff#0
BM25 0.000  error-codes#ORB-1202
BM25 0.000  error-codes#ORB-1101
BM25 0.000  dead-letter-queue#1
RRF  0.0320  error-codes#ORB-1301
RRF  0.0164  error-codes#ORB-1101
RRF  0.0161  error-codes#ORB-1202
```

BM25 finds the private issue first, but the filter removes it before fusing, so the community user's top 3 starts with the real answer. Add `"maintainers"` to `groups` and run it again: `issue-55` comes back on top at 0.0325.

## Quick check

```toy quiz
{"questions": [
  {"q": "A docs search uses only embeddings. Users who paste an exact error code often get the entry for a different code. What's the likely fix?",
   "options": ["A bigger embedding model", "Add a keyword arm such as BM25 and fuse the two rankings", "Return more results"],
   "answer": 1, "why": "Embeddings capture what a text is about, so similar codes look alike. Keyword search matches the exact string."},
  {"q": "A docs search always returns 3 results to maintainers, but often only 1 or 2 to other users. What's the likely cause?",
   "options": ["Private chunks are removed after the top-3 cut, leaving gaps", "RRF needs at least 5 chunks per list", "BM25 gives private chunks a score of 0"],
   "answer": 0, "why": "Filter inside each arm, before fusing and before the cut, so the top 3 holds only chunks the user may see."},
  {"q": "Why does reciprocal rank fusion use each chunk's rank rather than its raw score?",
   "options": ["Ranks are faster to compute", "BM25 scores and cosine similarities are on different scales", "Raw scores leak private data"],
   "answer": 1, "why": "A BM25 score of 0.5 and a cosine of 0.5 mean different things. Positions compare fairly across any two lists."}
]}
```

<details><summary>Go deeper: BM25 in numbers, and learned sparse retrieval</summary>

**Why rare words win.** BM25 weighs each query word by its inverse document frequency (IDF): how few chunks contain it. Take 100 chunks. If `job` appears in 90 and `ORB-1301` in 4, a common IDF form, ln(1 + (N − n + 0.5) / (n + 0.5)), gives:

| Word | Chunks with it (n) | IDF |
|---|---|---|
| `job` | 90 | about 0.11 |
| `ORB-1301` | 4 | about 3.11 |

One mention of the code outweighs a chunk full of `job`. Postgres's `ts_rank_cd` has no IDF, so both words count the same.

**A small-corpus quirk.** `rank_bm25`'s `BM25Okapi` uses ln((N − n + 0.5) / (n + 0.5)), which turns negative when a word is in more than half the chunks; the library then swaps in a small positive floor. On six chunks, a word in three of them scores 0, but a word in four gets the floor and scores higher. On a real corpus this rarely matters.

**Learned sparse retrieval.** Models in the SPLADE family give each text a weight for many vocabulary words, including related words the text never used. It still behaves like keyword search, so it would replace the BM25 arm, and RRF and the filter would stay the same.

</details>

## Next

The user now gets the right chunks, but chunks aren't an answer; [Day 28: Building the RAG Pipeline: Grounded Answers with Citations](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md) turns these chunks into an answer with checked quotes.
