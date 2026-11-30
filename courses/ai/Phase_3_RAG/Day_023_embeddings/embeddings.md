# Embeddings & Semantic Similarity

Search Orbit's 45 doc pages for "my task got executed two times" and word matching fails. The answer, "Troubleshooting: jobs running twice", shares only "got" and "two" with the question; the cron page shares three words, so word counting ranks cron first. You need search that matches meaning, not spelling.

## The big picture

```mermaid
flowchart TD
    Q["Question: my task got executed two times"] -->|"embedding model"| QV["Query vector: 1,536 numbers"]
    D["Six Orbit doc snippets"] -->|"same model"| DV["Six doc vectors"]
    QV --> C["Cosine similarity: do two vectors point the same way?"]
    DV --> C
    C -->|"sort, highest first"| R["Closest snippet = best match"]
```

An **embedding** is a list of numbers (a **vector**) that a model returns for a piece of text. The model places texts that mean similar things so their vectors point in similar directions. **Cosine similarity** scores how alike two directions are, from −1 to 1, so search becomes: embed the question, then find the doc vectors that point most nearly its way.

> **Coming from Software Engineering?** An embedding is a hash for meaning, with the opposite goal. A hash scatters similar inputs; an embedding puts "ran twice" and "executed two times" side by side.

## How it works

### 1. Three arrows by hand

Take three 2-D vectors: `a = [1, 1]`, `b = [2, 2]` and `c = [1, 0]`.

| Pair | Angle | Cosine | Straight-line distance |
|---|---|---|---|
| a and b | 0° | 1.000 | 1.414 |
| a and c | 45° | 0.707 | 1.000 |

Cosine is the [dot product](../../Appendix_Primers/A06_numpy_vectors.md) (multiply matching numbers, then add) divided by both lengths. For a and c: (1×1 + 1×0) / (1.414 × 1) = 0.707. By distance, `c` is closer to `a`; by direction, `b` is, because `b` is the same arrow made longer. Embeddings carry meaning in the direction, so search compares angles.

### 2. Call the embeddings API

One call embeds a whole list of texts, so send the six snippets and the question together:

```mermaid
sequenceDiagram
    participant App
    participant API as Embeddings API
    App->>API: model text-embedding-3-small, input: 6 snippets + 1 question
    API-->>App: 7 vectors of 1,536 numbers, each tagged with its input's index
    API-->>App: usage: tokens in (the whole bill, no output tokens)
```

`text-embedding-3-small` returns 1,536 numbers and costs $0.02 per 1M tokens; `text-embedding-3-large` returns 3,072 and costs $0.13 (prices as of 2026-11, [verify](https://developers.openai.com/api/docs/pricing)). The end block's eight texts are 171 tokens by `cl100k_base`, the embedding models' tokenizer; all 45 Orbit pages are about 64,000, so embedding the whole docs set costs about $0.0013. One input can hold at most 8,192 tokens; the largest Orbit page is 1,817. The `dimensions=` setting asks the `-3` models for a shorter vector, which is cheaper to store and loses some detail.

> **Watch out:** A vector compares only with vectors from the same model and the same `dimensions`. Change either and re-embed every doc: mixed sizes raise a shape error, and two models with the same size rank wrongly without any error.

### 3. Normalize, then take the dot product

**Normalizing** divides a vector by its length, so every vector has length 1 (a **unit vector**). Then the dot product alone is the cosine:

```mermaid
flowchart LR
    V["Any vector: b = [2, 2]"] -->|"divide by its length, 2.828"| U["Unit vector: [0.707, 0.707]"]
    U -->|"dot with unit a = [0.707, 0.707]"| D["0.5 + 0.5 = 1.000, the cosine"]
```

On unit vectors, straight-line (L2) distance ranks the same way as cosine, so use the dot product: it's the cheapest. With every doc vector as a row of one matrix, `docs @ query` scores them all in a single multiply. A score is a ranking signal, not a probability: compare scores for one query under one model, and never hard-code "0.8 means relevant".

### 4. Check it on your data

"Closest" is only useful if closest is right, so label a few queries with the snippets that answer them, before you look at any results. Then compute **hit@k**: for each query, 1 if any right snippet is in the top k, else 0, averaged over the queries. Picking the few-shot examples closest to a query ([Day 10](../../Phase_2_Building_with_LLM_APIs/Day_010_few_shot_prompting/few_shot_prompting.md)) is the same lookup, and the same check tests it.

| Query | Right snippets | Top 3 (illustrative) | hit@1 | hit@3 |
|---|---|---|---|---|
| my task got executed two times | duplicates, idempotency | duplicates, idempotency, cron | 1 | 1 |
| run a job 10 minutes from now | delays | cron, delays, duplicates | 0 | 1 |
| what happens after the last retry | dead-letter queue | dead-letter queue, idempotency, delays | 1 | 1 |

Here hit@1 is 2 / 3 = 0.67 and hit@3 is 3 / 3 = 1.00. Read the misses, not only the average: the cron snippet shares the words "run a job" with the second query. Three queries only catch big mistakes; [Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md) grows the set and adds sharper metrics.

## When to use it

| The lookup | Use | Why |
|---|---|---|
| A paraphrase: "my task got executed two times" | Embeddings | Matches meaning across different words |
| An exact string: `ORB-1101`, `heartbeat_seconds` | Keyword search, combined with embeddings in [Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md) | A code's letters matter, and embeddings often rank them poorly |
| An exact id or a filter: issue 188, version 3.x | A database query | Nothing to compare by meaning |

## Try it

Each point is a short text, and its arrow from the origin is its vector (the widget calls each point a word). The 2-D positions are made up so you can see the angles; real vectors have 1,536 numbers. "Cron schedules" sits nearest the question by distance, yet its cosine is lower than that of "Running twice" (the duplicates page), which is far away but points the same way.

```toy embedding
{"title": "Which snippet points the same way as the question?",
 "words": [
  {"word": "task executed two times", "x": 1, "y": 1},
  {"word": "Cron schedules", "x": 1.2, "y": 0.1},
  {"word": "Running twice", "x": 2.4, "y": 2.2},
  {"word": "Idempotency", "x": 2.0, "y": 1.4},
  {"word": "Delay", "x": 3.0, "y": -0.6},
  {"word": "Installation", "x": -1.2, "y": 1.6}]}
```

Drag "Running twice" farther out along its line: the distance grows and the cosine stays near 1. Then drag "Cron schedules" up toward the question's arrow and watch it climb the nearest list, which ranks by cosine.

## The code

```python
# script_id: day_023_embeddings/nearest_snippet
# run: needs key · uv add "openai>=3.46,<4" numpy
import os

import numpy as np
from openai import OpenAI

EMBED_MODEL = os.environ.get("ATLAS_EMBED_MODEL", "text-embedding-3-small")
SNIPPETS = {  # six passages from the Orbit docs, keyed by page id
    "troubleshooting-duplicates": (
        "A customer got two receipts, or a webhook fired twice, or a counter "
        "went up by two. This page explains why Orbit can run a job more "
        "than once and how to stop it from hurting."),
    "idempotency": (
        "Orbit delivers every job at least once, which means it will "
        "sometimes deliver a job more than once."),
    "scheduling-cron": (
        "Use app.schedule to run a job on a recurring schedule written as "
        "a cron expression."),
    "scheduling-delays": (
        "A delayed job is an ordinary job that workers can only see after a "
        "set amount of time has passed."),
    "installation": (
        "Orbit is a pure-Python package published to PyPI as orbit. The "
        "core package has no broker client."),
    "dead-letter-queue": (
        "When a job has used all of its attempts, Orbit stops retrying it "
        "and moves it to the dead-letter queue, logging ORB-1301 "
        "RetryExhausted."),
}
QUERIES = {  # each query and the pages a maintainer marked as right
    "my task got executed two times": {"troubleshooting-duplicates",
                                       "idempotency"},
    "run a job 10 minutes from now": {"scheduling-delays"},
}

doc_ids = list(SNIPPETS)
texts = list(SNIPPETS.values()) + list(QUERIES)
resp = OpenAI().embeddings.create(model=EMBED_MODEL, input=texts)
rows = sorted(resp.data, key=lambda d: d.index)  # row i belongs to texts[i]
vecs = np.array([d.embedding for d in rows])
vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)  # length 1
docs = vecs[:len(doc_ids)]
print(f"{len(texts)} texts x {vecs.shape[1]} numbers,",
      f"{resp.usage.prompt_tokens} tokens billed")

hits = 0
for query, q in zip(QUERIES, vecs[len(doc_ids):]):
    scores = docs @ q  # the cosine, because every row has length 1
    best = int(np.argmax(scores))
    hit = doc_ids[best] in QUERIES[query]
    hits += hit
    print(f"{query!r} -> {doc_ids[best]} {scores[best]:.3f}",
          "hit" if hit else "miss")
print(f"hit@1: {hits}/{len(QUERIES)}")
```

```text
Output pending: filled from a recorded run.
```

Each query prints its best snippet, its cosine and `hit` or `miss`, then the hit@1 total. The second query shares "run a job" with the cron snippet, not the delays one, so it shows whether the model matched the meaning or the words.

Cost: well under $0.001 on text-embedding-3-small, about 171 tokens at $0.02 per 1M (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "You switch a search app's query embeddings to a new model but keep the doc vectors made with the old one, at the same size. No error appears, but results look random. What's the likely cause?",
   "options": ["Vectors from different models can't be compared; re-embed the docs", "The new model needs a higher similarity threshold", "Cosine similarity stops working past 1,000 numbers"],
   "answer": 0, "why": "Each model places texts in its own space. Equal sizes let the maths run, so the mismatch fails without any error."},
  {"q": "A filter keeps documents with cosine above 0.8. After a change of embedding model, it returns nothing for most questions. What's the best fix?",
   "options": ["Lower the threshold to 0.5 everywhere", "Rank by score, take the top k, and set any threshold from labelled queries", "Switch from cosine to straight-line distance"],
   "answer": 1, "why": "A score ranks results within one model and one query. Its absolute value shifts between models, so a fixed cut-off breaks."},
  {"q": "For three labelled search queries, the first right result ranks 1st, 4th and 2nd. What is hit@3, the share of queries with a right result in the top 3?",
   "options": ["1.00", "0.67", "0.33"],
   "answer": 1, "why": "Two of the three queries have a right result in the top 3: 2 / 3 = 0.67. The 4th-place one counts as a miss at k = 3."}
]}
```

<details><summary>Go deeper: other jobs for embeddings</summary>

Search is the headline use, but the same "find the nearest vectors" lookup powers other features:

- **Deduplication:** embed issue titles and flag pairs whose cosine is above a threshold you tuned on labelled duplicates.
- **Classification by example:** embed a few labelled examples per class, then label a new text by its nearest examples. It's a cheap first triage step before an LLM call.
- **Routing:** send a question to the handler whose example questions sit closest.
- **Semantic caching:** reuse an earlier answer when a new question lands very close to an old one. The hard part is choosing a safe threshold, which [Day 85](../../Phase_9_Production/Day_085_caching_cost_scale/caching_cost_scale.md) covers.

Each one needs the same check as search: a few labelled cases, scored before you trust "closest".

</details>

## Next

Today's snippets were typed in, but real docs arrive as PDFs and HTML pages; [Day 24: Ingesting Documents: Parsing PDFs, HTML & More](../../Phase_3_RAG/Day_024_document_ingestion/document_ingestion.md) turns them into clean text you can embed.
