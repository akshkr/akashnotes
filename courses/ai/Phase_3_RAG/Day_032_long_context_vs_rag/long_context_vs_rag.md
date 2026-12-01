# Long Context vs RAG & Managed Retrieval

Nine days of retrieval work may be more than Atlas's docs need. All 45 Orbit pages come to about 65,000
tokens, 144,000 with the issues ([Day 5](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md)),
and `gpt-6-luna` accepts 922,000 in one request. Before you build RAG, check whether pasting everything, or a
hosted search, answers well enough for less work.

## The big picture

```mermaid
flowchart TD
    Q["A question about Orbit"] --> W["Whole manual: all 45 pages"]
    Q --> R["Right pages: your search picks 6 chunks"]
    Q --> L["Librarian: file_search in a hosted store"]
    W -->|"about 65,000 tokens"| M["Model"]
    R -->|"about 3,000 tokens"| M
    L -->|"its results, plus a fee per search"| M
    M --> A["Answer"]
```

**Long context** means pasting the whole corpus into every prompt, with no retrieval step. Prompt caching
([Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md)) makes
the repeated part cheap. Managed retrieval hands the index to OpenAI. You upload files into a **vector
store**, a hosted index that OpenAI chunks, embeds and searches. Then you attach the **`file_search`** tool,
which searches it during a call.

> **Coming from Software Engineering?** Long context is loading a small table into memory; RAG is querying
> an index; `file_search` is a managed search service. For a small, read-mostly table, the in-memory scan wins.

## How to decide

### 1. Three ways, three ways to fail

A new colleague has an Orbit question. You can hand them the whole manual, the right pages, or send them to
a librarian.

| Way | What you build | How it fails |
|---|---|---|
| Whole manual (long context) | One prompt with every page | You pay for every page on every question, and facts in the middle of a long prompt can be used less reliably ([Day 5](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md)) |
| Right pages (your own RAG) | Ingestion, an index, search and evals | A missed chunk means the model never sees the answer ([Day 29](../Day_029_retrieval_evaluation/retrieval_evaluation.md)) |
| A librarian (`file_search`) | One upload, then one tool on each call | You can't tune its chunking or ranking, and its citations name a whole file, not a quote |

### 2. How the librarian answers

```mermaid
sequenceDiagram
    participant A as Atlas
    participant API as OpenAI
    participant VS as Vector store
    A->>API: upload the 45 pages, once
    API->>VS: chunk, embed, index
    A->>API: question + file_search tool
    API->>VS: the model searches
    VS-->>API: the best-ranked chunks
    API-->>A: answer + citations naming files
```

The results the model reads bill as input tokens, and each search adds a fee of $2.50 per 1,000 calls.
Storage costs $0.10 per GB a day past the first free GB; Orbit's pages are about 250 KB of text.

### 3. Price one question each way

Use `gpt-6-luna`'s prices: $0.10 per 1M input tokens, $0.125 per 1M for a cache write, $0.01 per 1M for a
cache read and $0.50 per 1M output. Assume 400 output tokens per answer (illustrative).

| Way | Input tokens | Cost per question |
|---|---|---|
| Long context, no cache | 65,000 | 65,000 × $0.10/1M + 400 × $0.50/1M = $0.0067 |
| Long context, first call (cache write) | 64,900 written + 100 plain | $0.0083 |
| Long context, cache hit | 64,900 read + 100 plain | $0.0009 |
| Your own RAG, 6 chunks | about 3,000 (illustrative) | $0.0005 |
| `file_search`, one search | about 5,000 (illustrative) | $0.0007 of tokens + $0.0025 fee = $0.0032 |

A warm cache puts long context at about twice the cost of your own RAG, and the fee is most of the
`file_search` bill. Past 272,000 input tokens, the whole request bills at 2× input and 1.5× output. A
300,000-token corpus then costs $0.0603 a question uncached: nine times Orbit's price for under five times
the tokens. Prices are as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing).

> **Watch out:** The cache matches from the first token. A timestamp at the top, or pages in a different order
> each call, turns every call into a miss, and each miss pays the write: $0.0083, not $0.0009.

### 4. Decide, then measure

```mermaid
flowchart TD
    S{"Corpus under 272K tokens?"} -->|"no"| C
    S -->|"yes"| E{"Same for every user, and rarely edited?"}
    E -->|"yes"| L["Long context + caching"]
    E -->|"no"| C{"Need your own ranking, or quotes checked in code?"}
    C -->|"yes"| R["Your own RAG (Days 23–31)"]
    C -->|"no"| F["file_search"]
```

| Factor | Long context + caching | Your own RAG | `file_search` |
|---|---|---|---|
| Corpus size | Up to 272K tokens before the surcharge; 922K at most | Any size | Large; storage past 1 GB is billed |
| Change rate | Each edit rewrites the cache | Re-index the changed pages | Re-upload the changed files |
| Cost per question | $0.0009 warm, $0.0083 on a write | $0.0005, plus a database to run | $0.0032, mostly the fee |
| Accuracy | Sees every page, so no retrieval misses | As good as your search | As good as its search, which you can't tune |
| Control | No per-user filtering | Any filter you write, and quote checks | Filters on file attributes; file-level citations, so no quote checks |

Atlas's docs pass the first two questions: about 65,000 tokens, the same for everyone, rarely changed. So
long context with caching is the cheapest place to start for the docs, with nothing to build. Orbit's
issues are different: they change daily and only maintainers may read them, so long context is out. Atlas
also checks each answer's quote ([Day 28](../Day_028_rag_pipeline/rag_pipeline.md)), which `file_search`'s
file-level citations can't support. So the issues stay in your own RAG, behind the permission filter from
[Day 27](../Day_027_hybrid_search/hybrid_search.md). Whichever you pick, check its answers on real
questions first, which is what the code does.

## The code

```python
# script_id: day_032_long_context_vs_rag/two_ways
# run: needs key · uv add "openai>=3.46,<4"
import os
from pathlib import Path
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
# gpt-6-luna, USD per 1M tokens, as of 2026-11 (verify on the pricing page)
PRICE = {"input": 0.10, "write": 0.125, "cached": 0.01, "output": 0.50,
         "search": 2_500.00}  # per 1M file_search calls, so $2.50 per 1k
QUESTIONS = {  # from eval/qa_gold.jsonl: a word the right answer contains
    "Which Orbit release fixed the Redis reconnect storm?": "3.1.2",
    "What does ORB-1202 mean and how should I fix it?": "PayloadTooLarge",
    "Does Orbit serve a Prometheus /metrics endpoint?": "OTLP",
}
RULES = "You are Atlas. Answer in two sentences, only from the Orbit docs."
client = OpenAI()
pages = sorted((DATA_DIR / "docs").glob("*.md"))  # same order every call
manual = "\n\n".join(p.read_text(encoding="utf-8") for p in pages)

def cost(usage, searches=0):  # Day 18's cost_from_usage, plus the fee
    d = usage.input_tokens_details
    plain = usage.input_tokens - d.cached_tokens - d.cache_write_tokens
    dollars = (plain * PRICE["input"] + d.cached_tokens * PRICE["cached"]
               + d.cache_write_tokens * PRICE["write"]
               + usage.output_tokens * PRICE["output"])
    return (dollars + searches * PRICE["search"]) / 1_000_000

def long_context(question):
    docs = {"type": "input_text", "text": manual,
            "prompt_cache_breakpoint": {"mode": "explicit"}}  # cache to here
    r = client.responses.create(
        model=MODEL, instructions=RULES,
        prompt_cache_options={"mode": "explicit"},  # only the breakpoint
        input=[{"role": "developer", "content": [docs]},
               {"role": "user", "content": question}])  # varies, so last
    return r.output_text, cost(r.usage)

store = client.vector_stores.create(  # expires even if the delete never runs
    name="atlas-docs", expires_after={"anchor": "last_active_at", "days": 1})
file_ids = []
for p in pages:  # OpenAI chunks, embeds and indexes each page
    f = client.vector_stores.files.upload_and_poll(
        vector_store_id=store.id, file=(p.name, p.read_bytes()))
    file_ids.append(f.id)
    if f.status != "completed":  # don't query half an index
        raise RuntimeError(f"{p.name} not indexed: {f.last_error}")

def file_search(question):
    tool = {"type": "file_search", "vector_store_ids": [store.id]}
    r = client.responses.create(model=MODEL, instructions=RULES,
                                input=question, tools=[tool])
    searches = [i for i in r.output if i.type == "file_search_call"]
    return r.output_text, cost(r.usage, len(searches))

for question, word in QUESTIONS.items():
    for ask in (long_context, file_search):
        text, usd = ask(question)
        verdict = "right" if word.lower() in text.lower() else "wrong"
        print(f"{ask.__name__:<13}${usd:.4f}  {verdict}  {question[:40]}")
client.vector_stores.delete(store.id)  # stops the storage meter
for file_id in file_ids:  # the uploaded files outlive the store
    client.files.delete(file_id)
```

```text
Output pending: filled from a recorded run.
```

Look for two rows per question. The first `long_context` row pays the cache write (about $0.008,
illustrative), the next two read it (about $0.001), and each `file_search` row costs about $0.003, mostly
the fee. A `wrong` only means the key word is missing, so read that answer before you trust the verdict.

Cost: about $0.02 on gpt-6-luna for the six calls (illustrative token counts; prices as of 2026-11; verify
at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An assistant using OpenAI's hosted file_search costs about $0.0032 per answer on gpt-6-luna, but only $0.0007 of that is tokens. Where does the rest come from?",
   "options": ["Storage for its 250 KB vector store", "The fee of $2.50 per 1,000 searches", "Cache writes for the chunks it read"],
   "answer": 1, "why": "Each search adds $0.0025, most of a cheap model's bill, and the first GB of storage is free. Count searches, not only tokens."},
  {"q": "A team's docs are 65,000 tokens, the same for every user, edited about once a week, and asked about hundreds of times a day. What should they try first?",
   "options": ["Long context with prompt caching", "Their own RAG with a reranker", "A bigger model with no docs in the prompt"],
   "answer": 0, "why": "It fits well under the 272K-token surcharge line and the cache stays warm, so there's nothing to build. Check accuracy on real questions before trusting it."},
  {"q": "An assistant must show the exact sentence each answer relies on, checked in code. Which option can't do that on its own?",
   "options": ["Your own RAG with a quote check", "Long context with quoted citations", "Hosted file_search"],
   "answer": 2, "why": "A file_search citation names a whole file, not a quote, so there's nothing word-for-word to check."}
]}
```

<details><summary>Go deeper: filters and the hosted store's other knobs</summary>

Orbit's pages carry `applies_to` (`3.x`, `2.x` or `all`) in their front matter. Pass it as an attribute
when you upload, `attributes={"applies_to": "3.x"}`, and the tool can filter on it before ranking:

```json
{"type": "file_search", "vector_store_ids": ["vs_..."], "max_num_results": 4,
 "filters": {"type": "in", "key": "applies_to", "value": ["3.x", "all"]}}
```

A 3.x user then never gets the 2.x environment-variable page.

The model's searches are hidden unless you ask: add `include=["file_search_call.results"]` to the call to
see what it read. To score the hosted index on its own, call
`client.vector_stores.search(vector_store_id=..., query=..., max_num_results=5)` with no model at all, and
grade the files it returns as you graded your own search in
[Day 29](../Day_029_retrieval_evaluation/retrieval_evaluation.md).

The rest of the tuning surface is small: `ranking_options` (a score threshold and hybrid weights) and a
`chunking_strategy` when you create the store or upload a file. That's the point of a managed service, and
the reason to build your own when you need more.

</details>

## Next

Some questions are about counts and dates in Orbit's issue tracker, not pages:
[Day 33: RAG over Structured Data: Text-to-SQL, Tables & Graphs](../Day_033_text_to_sql/text_to_sql.md)
answers them with SQL.
