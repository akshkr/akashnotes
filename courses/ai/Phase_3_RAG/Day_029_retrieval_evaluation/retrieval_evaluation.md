# Evaluating Retrieval

Search Orbit's docs for `ORB-1101` and the page that defines it comes back 11th. Atlas puts only the top 5 pages in the prompt, so the model never sees the definition. A better prompt or a bigger model can't fix that, and you only find out if you measure search on its own.

## The big picture

```mermaid
flowchart TD
    L["Labelled queries: a question and the pages that answer it"]
    L -->|"the question"| R["Retriever: keyword, vector or hybrid"]
    R -->|"pages, best first"| S["Score the ranking against the labels"]
    L -->|"the right pages"| S
    S --> M["recall@k and MRR"]
    M -->|"save as the baseline"| B["Change one thing"]
    B -->|"re-run and compare"| R
```

A **labelled query** is a question plus the pages a person marked as answering it. **Recall@k** asks how many of those pages made the top k. **MRR** (mean reciprocal rank) asks how high the first right page sits. Measure both before you tune the chunker, the prompt or the model, because often the answer went wrong at search.

> **Coming from Software Engineering?** A labelled query is a unit test for search: for this input, these pages must come back. The baseline is the test run every change must beat.

## How it works

### 1. Score one ranking by hand

[Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md) labelled three queries by hand; Orbit ships 40 in `eval/retrieval_queries.jsonl`. Here is one:

```json
{"id": "rq-001", "query": "ORB-1101",
 "relevant_doc_ids": ["error-codes", "leases-and-heartbeats",
                      "troubleshooting-duplicates"],
 "kind": "exact_term"}
```

A keyword search ([Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md)) returns these five pages first. The bold one is relevant:

| Position | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Page | observability-tracing | retries-and-backoff | **leases-and-heartbeats** | migrating-2-to-3 | concepts-jobs |

The other two right pages land further down: `troubleshooting-duplicates` 6th, `error-codes` 11th. `ORB-1101` appears on 21 of Orbit's 45 pages, so the exact term doesn't single out the page that defines it.

### 2. Recall@k and MRR

For one query, recall@k is the right pages in the top k divided by all the right pages. Reciprocal rank is 1 divided by the position of the first right page, or 0 if none came back. MRR averages it over every query. For `ORB-1101`:

| k | Right pages in the top k | recall@k |
|---|---|---|
| 1 | none | 0.00 |
| 5 | leases-and-heartbeats | 0.33 |
| 10 | + troubleshooting-duplicates | 0.67 |
| 20 | + error-codes | 1.00 |

Its reciprocal rank is 1 ÷ 3 = 0.33. The same ranking scores 0.33 or 1.00 depending on k, so pick the k your prompt holds: here, 5. Primer [A12](../../Appendix_Primers/A12_eval_metrics_basics.md) covers recall and precision if they're new.

> **Watch out:** Count pages, not chunks, since three chunks of one page can fill the top 5; and score at the k your prompt holds, since recall@20 credits pages the model never sees. Check each label against the docs folder, too: a mistyped page id counts as a miss forever.

### 3. Grow the labelled set

Forty queries is a start. Real user questions, such as Orbit's 240 issue titles, make good new cases. The trap is labelling from only your current retriever's results: a better one that finds a page yours missed would score lower. Pool candidates from several retrievers first.

```mermaid
flowchart TD
    Q["New question"] --> A["Keyword search: top 10"]
    Q --> V["Vector search: top 10"]
    A --> P["Pool: every page either found, in name order"]
    V --> P
    P -->|"a person reads each page"| L["Labels: the pages that answer it"]
    L --> F["Add to the labelled file"]
```

Sorting the pool by name hides which retriever found each page, so the labels don't favour either one. [Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md) grows the full eval dataset.

### 4. Which stage failed?

When an answer is wrong, find where the right page was lost before you change anything.

```mermaid
flowchart TD
    W["Answer is wrong"] --> P{"Right page in the top 20?"}
    P -->|"no"| R["Retrieval: chunking, embeddings, hybrid search"]
    P -->|"yes"| C{"Right page in the 5 sent to the model?"}
    C -->|"no"| K["Ranking: rerank, or send more"]
    C -->|"yes"| U{"Does the answer use it?"}
    U -->|"no"| G["Generation: the prompt or the model"]
    U -->|"yes"| J["Search did its job; judge the answer itself"]
```

Say Atlas gets the meaning of `ORB-1101` wrong. Its definition is in `error-codes`, 11th: in the top 20, out of the prompt. That's a ranking failure, which a reranker ([Day 31](../../Phase_3_RAG/Day_031_reranking_contextual_retrieval/reranking_contextual_retrieval.md)) can fix and a bigger model can't.

## The code

```python
# script_id: day_029_retrieval_evaluation/score_rankings
# run: runs · no installs (Python 3.11+)
from statistics import mean

# Five labelled queries from eval/retrieval_queries.jsonl: the pages that
# answer each one, and the top 5 pages a keyword search returned for it.
CASES = {
    "ORB-1101": (
        {"error-codes", "leases-and-heartbeats", "troubleshooting-duplicates"},
        ["observability-tracing", "retries-and-backoff",
         "leases-and-heartbeats", "migrating-2-to-3", "concepts-jobs"]),
    "orbit migrate-config orbit.ini": (
        {"migrating-2-to-3", "cli-reference"},
        ["retries-and-backoff", "cli-reference", "installation",
         "error-codes", "concepts-brokers"]),
    "why did my job run twice": (
        {"troubleshooting-duplicates", "leases-and-heartbeats", "idempotency"},
        ["troubleshooting-duplicates", "faq", "flows-steps-and-state",
         "leases-and-heartbeats", "quickstart"]),
    "how long does Orbit keep a job's return value": (
        {"results-backend"},
        ["index", "results-backend", "deployment-docker",
         "performance-tuning", "api-reference-flow"]),
    "how does one step of a workflow get the output of an earlier step": (
        {"flows-steps-and-state"},
        ["migrating-2-to-3", "contributing", "security", "flows-overview",
         "troubleshooting-memory"]),
}


def recall_at_k(ranked, relevant, k):
    """Share of the relevant pages that appear in the top k."""
    found = set(ranked[:k]) & relevant
    return len(found) / len(relevant)


def reciprocal_rank(ranked, relevant):
    """1 / position of the first relevant page; 0 if none came back."""
    for position, page in enumerate(ranked, start=1):
        if page in relevant:
            return 1 / position
    return 0.0


recalls = []
rr_scores = []
for query, (relevant, ranked) in CASES.items():
    recall = recall_at_k(ranked, relevant, k=5)
    rr = reciprocal_rank(ranked, relevant)
    recalls.append(recall)
    rr_scores.append(rr)
    missing = ", ".join(sorted(relevant - set(ranked))) or "none"
    print(query)
    print(f"  recall@5 {recall:.2f}  RR {rr:.2f}  missing: {missing}")

print(f"\nrecall@5 {mean(recalls):.2f}  MRR {mean(rr_scores):.2f}")
```

```text
ORB-1101
  recall@5 0.33  RR 0.33  missing: error-codes, troubleshooting-duplicates
orbit migrate-config orbit.ini
  recall@5 0.50  RR 0.50  missing: migrating-2-to-3
why did my job run twice
  recall@5 0.67  RR 1.00  missing: idempotency
how long does Orbit keep a job's return value
  recall@5 1.00  RR 0.50  missing: none
how does one step of a workflow get the output of an earlier step
  recall@5 0.00  RR 0.00  missing: flows-steps-and-state

recall@5 0.50  MRR 0.47
```

Read the misses before the averages. The last query says "workflow", "earlier" and "output" where its page says "flow", "upstream" and "result", so keyword search ranks other pages first: the wording gap vector search exists for. Only the top 5 are typed in, so a right page below 5th scores an RR of 0.

## Quick check

```toy quiz
{"questions": [
  {"q": "A RAG app sends the top 5 search results to the model. Its retrieval report shows recall@20 = 0.95, yet answers keep missing facts. What should you check first?",
   "options": ["Recall@5, the k the prompt actually holds", "A bigger model", "A longer system prompt"],
   "answer": 0, "why": "Recall@20 credits pages that rank 6th to 20th, which the model never sees. Score at the k you send."},
  {"q": "An answer is wrong. The page that answers the question ranks 11th of 20, and the app sends the top 5 to the model. Which stage failed?",
   "options": ["Retrieval: search never found the page", "Ranking: the page was found but ranked too low", "Generation: the model ignored the page"],
   "answer": 1, "why": "The page is in the results but not in the prompt. A reranker or a larger k fixes ranking; a new model can't use a page it never got."},
  {"q": "A team labelled its test queries using only their keyword search's top 10. A new vector search finds pages they never labelled and scores lower. What's the likely cause?",
   "options": ["Vector search is worse at every query", "The labels favour the old search, because only its results were judged", "Recall can't compare two retrievers"],
   "answer": 1, "why": "A page nobody judged counts as wrong. Pool candidates from several retrievers before labelling, so the answer key is fair to all of them."}
]}
```

<details><summary>Go deeper: precision@k and NDCG</summary>

**Precision@k** is the right pages in the top k divided by k. For `ORB-1101`, 1 of the top 5 is right, so precision@5 = 0.2. Recall asks "did the evidence arrive?"; precision asks "how much of the prompt is noise?". With 5 slots, every wrong page is a slot the right one didn't get.

**NDCG** (normalised discounted cumulative gain) scores the whole order and allows graded labels. One page might define the code (gain 2) and another only mention it (gain 1). Each right page adds its gain divided by log2(position + 1), so lower positions count less. You then divide by the best possible score, so 1.0 means a perfect order.

For `ORB-1101` with plain 0-or-1 labels, the only right page in the top 5 is 3rd: 1 ÷ log2(4) = 0.5. The best order puts all three right pages first: 1 + 0.63 + 0.5 = 2.13. NDCG@5 is 0.5 ÷ 2.13 = 0.23.

Reach for NDCG when some pages matter more than others. For a RAG prompt with a few slots, recall@k and MRR usually tell you what to fix.

</details>

## Next

Good retrieval numbers don't mean the answer is right: the model can still misread a page it was given, which [Day 30: Evaluating RAG Answers](../../Phase_3_RAG/Day_030_answer_evaluation/answer_evaluation.md) measures.
