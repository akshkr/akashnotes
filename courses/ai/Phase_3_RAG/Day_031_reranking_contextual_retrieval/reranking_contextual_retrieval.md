# Improving Retrieval: Reranking & Contextual Retrieval

An invoice job that runs for 7 minutes emails each big customer twice. Search finds the two Orbit chunks that explain why, but ranks them 7th and 8th, and only the top 5 reach the prompt. One of them never even uses the word "twice".

## The big picture

```mermaid
flowchart TD
    C["Each chunk, once, when you index"] -->|"a model adds a short note"| I[("Index: note + chunk")]
    Q["Question"] --> H["Hybrid search (Day 27): fast, rough"]
    I --> H
    H -->|"top 20: the shortlist"| R["Reranker: reads the question and each chunk together"]
    R -->|"best 5"| M["Model writes the answer"]
```

There are two fixes, one at each end. A **reranker** is a second, slower model that re-sorts the **shortlist** (the top 20 or so that search returned) so the best chunks reach the top 5. **Contextual retrieval** adds a line of context to every chunk before you index it, so a chunk cut off from its page can still be found.

> **Coming from Software Engineering?** Retrieve-then-rerank is a cheap index scan followed by an expensive `ORDER BY` that runs only on the rows the scan returned.

## How it works

### 1. Re-sort four candidates by hand

The question is "My invoice PDF job uses a C extension. Why does it run twice?" Here are four of the eight chunks hybrid search returned. Read each one next to the question:

| Page | What the chunk says | First stage | Your read |
|---|---|---|---|
| `broker-redis` | Jobs run twice after a Redis restart | 2 | 4 |
| `idempotency` | A lease expires on a slow job and a second worker picks it up | 3 | 3 |
| `error-codes` | ORB-1101: a job outlived its lease, so it may run twice | 7 | 2 |
| `leases-and-heartbeats` | Heartbeats are blocked by a C extension that holds the GIL (Python's global lock) | 8 | 1 |

The leases chunk names the cause, so it goes first. Reranking only moves what it was given. The same four pages come back, so it can't rescue a page search never returned.

### 2. Let a cross-encoder do the reading

```mermaid
flowchart LR
    subgraph B["Bi-encoder: search (Day 23)"]
        Q1["Question"] --> V1["Vector"]
        C1["Chunk"] -->|"embedded ahead of time"| V2["Vector"]
        V1 --> S1["Closeness"]
        V2 --> S1
    end
    subgraph X["Cross-encoder: reranker"]
        P["Question + chunk, read as one input"] --> S2["One relevance score"]
    end
```

Search is a **bi-encoder**: it embeds the question and each chunk separately, which is fast, but the model never sees the two side by side. A **cross-encoder** reads them together, so it can tell whether this chunk answers this question. Nothing can be computed ahead of time, though: it costs one model pass per candidate on every query. So run it on the shortlist only. Scoring 20 chunks with `cross-encoder/ms-marco-MiniLM-L6-v2` took about 0.1 s on a laptop CPU (one measurement on an M3 Pro). The code below reranks all eight chunks:

| New rank | Page | Score | First stage |
|---|---|---|---|
| 1 | `error-codes` | -2.3 | 7 |
| 2 | `broker-redis` | -2.9 | 2 |
| 3 | `troubleshooting-duplicates` | -3.6 | 1 |
| 4 | `leases-and-heartbeats` | -6.0 | 8 |
| 5 | `idempotency` | -6.6 | 3 |

Both right pages now reach the prompt. The scores are **logits**, raw outputs where only the order means anything, so negative numbers are normal. The leases chunk is still only 4th, below a Redis page, because it never mentions running twice. Other rerankers fit behind the code's `rerank()` function: Cohere's `rerank-v5.0-fast` returns 0–1 scores and is billed per search, or you can ask an LLM to sort a numbered list.

> **Watch out:** Rerank a wider shortlist than you keep. Reranking the top 5 down to 5 returns the same five pages, so recall@5 can't move.

### 3. Put a sticky note on every chunk

The leases chunk lost its page's opening line, the one that says leases are "the main reason a job can run twice". Contextual retrieval puts that context back. When you index, a model reads the whole page and one chunk, then writes a note of one or two sentences:

```mermaid
flowchart TD
    P["The whole page"] --> M["Model"]
    K["One chunk"] --> M
    M -->|"1-2 sentences: where this chunk sits"| N["Note"]
    N --> E["Embedding of note + chunk"]
    N --> W["Keyword index of note + chunk"]
```

```text
before:  The worker is alive but heartbeats are blocked. The usual cause is a C
         extension that holds the GIL.
after:   Leases and heartbeats: why a long job runs twice (ORB-1101). Blocked
         heartbeats let the lease expire. The worker is alive but heartbeats ...
```

Day 25's [contextual header](../../Phase_3_RAG/Day_025_chunking/chunking.md) gave every chunk on a page the same label. The note is written for one chunk, so it can add the words people search with. With the note, the reranker scores the leases chunk 3.6, first. The cost is one model call per chunk, paid when you index and again only for chunks that change. For Orbit's 45 pages that's a few cents on `gpt-6-luna` (estimated from token counts), less if each prompt puts the page first so [Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md)'s prompt caching reuses it.

### 4. Measure what each step bought

| Step | What it fixes | Per query | One time | Right pages for today's question |
|---|---|---|---|---|
| Hybrid search | (the baseline) | none | none | 7th and 8th, both out |
| + rerank | Right page in the shortlist, but low | One pass per candidate | none | 1st and 4th |
| + notes | A chunk that lost its page's words | none | One call per chunk | 2nd and 1st |

One question proves nothing. Score each step with [Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md)'s recall@5 and MRR on the 40 labelled queries, and keep a step only if it beats the one before. Day 29's stage check tells you which fix to try first. If the right page is in the top 20 but not the top 5, rerank. If it isn't in the top 20 at all, add notes.

## The code

```python
# script_id: day_031_reranking_contextual_retrieval/rerank_shortlist
# run: runs · uv add "sentence-transformers>=6.2,<7" (first run: a 91 MB model)
from sentence_transformers import CrossEncoder

QUESTION = "My invoice PDF job uses a C extension. Why does it run twice?"
SHORTLIST = [  # stand-in: Day 27's hybrid search, best first; 5 fit the prompt
    ("troubleshooting-duplicates", "A customer got two receipts, or a webhook "
     "fired twice. This page explains why Orbit can run a job more than once."),
    ("broker-redis", "Jobs run twice after a Redis restart: AOF disabled; "
     "lease state lost."),
    ("idempotency", "A double-clicked Pay button enqueues twice. A lease "
     "expires on a slow job and a second worker picks it up."),
    ("deployment-docker", "A worker that is killed in the middle of a job "
     "never acknowledges it, so the job runs again on another worker."),
    ("api-reference-orbit", "Around DST changes, runs can fire late or twice "
     "and log ScheduleDrift (ORB-1402)."),
    ("broker-sqs", "SQS drops duplicate sends within its 5-minute "
     "deduplication interval."),
    ("error-codes", "ORB-1101 LeaseExpired. Cause: A job outlived its lease, "
     "so it may run twice."),
    ("leases-and-heartbeats", "The worker is alive but heartbeats are "
     "blocked. The usual cause is a C extension that holds the GIL."),
]
# stand-in for the note a model writes for this chunk when you index (step 3)
NOTE = ("Leases and heartbeats: why a long job runs twice (ORB-1101). "
        "Blocked heartbeats let the lease expire.")

model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L6-v2")


def rerank(question, shortlist):
    """Read the question with each chunk; return {page: (rank, score)}."""
    ranked = model.rank(question, [text for _, text in shortlist])
    return {shortlist[r["corpus_id"]][0]: (rank, r["score"])
            for rank, r in enumerate(ranked, start=1)}


with_note = [
    (page, f"{NOTE} {text}" if page == "leases-and-heartbeats" else text)
    for page, text in SHORTLIST
]
plain = rerank(QUESTION, SHORTLIST)
noted = rerank(QUESTION, with_note)
print(f"{'page':<27}{'first':>6}{'reranked':>10}{'score':>7}"
      f"{'+ note':>8}{'score':>7}")
for first, (page, _) in enumerate(SHORTLIST, start=1):
    rank, score = plain[page]
    rank2, score2 = noted[page]
    print(f"{page:<27}{first:>6}{rank:>10}{score:>7.1f}"
          f"{rank2:>8}{score2:>7.1f}")
```

```text
page                        first  reranked  score  + note  score
troubleshooting-duplicates      1         3   -3.6       4   -3.6
broker-redis                    2         2   -2.9       3   -2.9
idempotency                     3         5   -6.6       5   -6.6
deployment-docker               4         7   -9.7       7   -9.7
api-reference-orbit             5         6   -7.9       6   -7.9
broker-sqs                      6         8  -11.1       8  -11.1
error-codes                     7         1   -2.3       2   -2.3
leases-and-heartbeats           8         4   -6.0       1    3.6
```

Read down the `first` column, then across. The two right pages start out of the prompt at 7th and 8th. The reranker lifts them to 1st and 4th, and the note lifts the leases chunk to 1st. Only that one chunk's score changes, because only its text changed. The install pulls in PyTorch, a large
download (much larger on Linux, which fetches GPU libraries).

## Quick check

```toy quiz
{"questions": [
  {"q": "A team reranks its top 5 search results and keeps 5. Recall@5 doesn't move at all. What's the likely cause?",
   "options": ["The reranker model is too small", "Reranking only reorders, so the same five pages come back", "The chunks are too long for the reranker"],
   "answer": 1, "why": "A reranker can only promote what it was given. Fetch a wider shortlist, say 20, and keep the best 5."},
  {"q": "A cross-encoder scores the best chunk -2.3. A teammate drops every chunk scoring under 0.5 and gets no results. Why?",
   "options": ["The scores are logits: only their order means anything", "The model failed to load", "Negative scores mean the question was empty"],
   "answer": 0, "why": "Raw cross-encoder scores aren't probabilities. Compare them by order, or use a reranker with calibrated 0–1 scores and tune any cut-off on labelled queries."},
  {"q": "The right chunk answers the question, but it never uses the user's words, and even after reranking it stays low. What helps most?",
   "options": ["A larger shortlist", "Adding a short context note to each chunk before indexing", "A bigger answer model"],
   "answer": 1, "why": "The chunk lost its page's context when it was cut. A note written for it at index time adds the words people search with."}
]}
```

<details><summary>Go deeper: multi-query and HyDE</summary>

Both fixes above change the index or the ranking. Two other tricks change the **query** instead.

- **Multi-query:** a cheap model call rewrites the question a few ways, in words the docs might use. "Why does my PDF job run twice?" might become "lease expiry duplicate execution" and "long job runs again after worker timeout". You search with each version and fuse the result lists with [Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md)'s reciprocal rank fusion.
- **HyDE** (hypothetical document embeddings): the model writes a short, made-up answer passage, and you search with that passage. A passage looks more like the chunks you want than a short question does. It may be wrong, but it's only used to search and never shown to the user.

Both add a model call before search starts, so every query pays for them in latency and tokens. They tend to help vague or multi-step questions and do little for exact terms like an error code. Measure them on Day 29's labelled queries like any other step. [Day 52](../../Phase_6_Agents/Day_052_agentic_rag/agentic_rag.md) takes the idea further: an agent that decides when to search again.

</details>

## Next

Better ranking still assumes you need search at all; [Day 32: Long Context vs RAG & Managed Retrieval](../../Phase_3_RAG/Day_032_long_context_vs_rag/long_context_vs_rag.md) decides when to send the whole corpus or hand retrieval to a managed service.
