# Capstone R2: Ask, a RAG Assistant with a UI

Atlas can answer an Orbit question with checked quotes, but only inside your notebook. Orbit's maintainers can't try it, and nobody can say which of Phase 3's fixes moved recall on the 20 held-out retrieval queries.

## The big picture

```mermaid
flowchart TD
    ING["ingest.py: docs and issues to chunks, with groups (Days 24, 25, 27)"] --> EMB["embed.py: vectors (Day 23)"]
    EMB --> IDX["index.py: pgvector, hybrid search (Days 26, 27)"]
    IDX -->|"export, public only"| SN["snapshot: public chunks (Day 34)"]
    IDX -->|"docs and issues"| RAG["rag.py: retrieve, answer as claims, check them (Day 28)"]
    SN -->|"docs only"| RAG
    RR["rerank.py: second ranking (Day 31)"] --> RAG
    RAG --> UI["ui/app.py: Gradio chat (Day 34)"]
    RAG --> EV["evals/: recall@5, MRR, faithfulness (Days 29, 30)"]
```

R2 is Phase 3 assembled into the same `atlas` package R1 started. Most boxes already exist. One new box is a **snapshot**: a folder holding a copy of the index, with only the chunks one group may read. The other is a chat page built with **Gradio**, a Python library that turns a function into a web app. The evals measure every retrieval fix before and after, and fail the build when a score drops.

> **Coming from Software Engineering?** The demo is a read replica with the private tables left out. A bug in the query can't leak a row that was never copied.

## What this release adds

### Ingest, hybrid search, rerank, cite

Here is one question, "What does ORB-1202 mean and how should I fix it?", traced through the whole pipeline.

```mermaid
flowchart TD
    I["Ingest: 45 docs pages (public), 240 issues (maintainers)"] --> H["Hybrid search: 20 candidates the asker may read"]
    Q["Question: What does ORB-1202 mean?"] --> H
    H --> R["Rerank: keep the best 6"]
    R --> P["Pack whole sources, up to 3,000 tokens"]
    P --> M["Model: claims, each with a doc_id and a quote"]
    M --> C{"Is each quote in the source it cites?"}
    C -->|"yes"| K["Kept: shown with its source"]
    C -->|"no"| S["Struck: dropped"]
```

Embeddings blur an identifier like `ORB-1202`, so vector search alone can miss `error-codes`; BM25's exact match puts it in the pool. The reranker's job is to lift the page that defines the code above the many pages that only mention it. Say the model sends back three claims (illustrative):

| Sentence | Cites | Quote | Check |
|---|---|---|---|
| ORB-1202 means the arguments are over the payload limit. | `error-codes` | "The arguments, or a Flow step result, are over [limits] max_payload_kb" | kept |
| Store the large data elsewhere and pass a reference. | `error-codes` | "Store large data elsewhere and pass a reference" | kept |
| Raising the limit is rarely the right fix. | `performance-tuning` | "raising the limit is rarely right" | struck |

The third sentence is true, but its quote is a paraphrase, so `check_claims()` strikes it. A true sentence lost is the price of never showing an invented one. With no claim left, Atlas says "I don't know."

### Who can see what

The groups rule comes from [Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md). Docs are readable by `public`, issues only by `maintainers`, and a source nobody has labelled gets no groups, so nobody can read it.

| Where it runs | Index it loads | Asks as | ORB-1202 can find |
|---|---|---|---|
| The evals, your laptop | pgvector: docs and issues | `("public",)` | the docs only |
| A maintainer, your laptop | pgvector: docs and issues | `("public", "maintainers")` | the docs, plus issue #158, "Is it safe to raise max_payload_kb to 4096…" |
| The public demo | `snapshots/public` | `("public",)` | the docs only |

The demo doesn't rely on the filter alone. `build_index` exports a snapshot that holds only public chunks, and the app loads nothing else, so no issue text is in the process to leak. An eval still checks the filter: it searches 20 issue titles as `("public",)`, and any maintainer chunk in the top 10 is a leak.

> **Watch out:** Never serve or share `snapshots/all`, the full snapshot `build_index --backend memory` writes for evals without Postgres. It holds issue text, which can quote reporters' emails, hostnames and pasted tokens, and the share link below hands it to anyone who has the URL.

### A chat anyone can try

`respond()` is the function Gradio calls with each message. It checks a spend guard first (at most 500 characters, 10 requests a minute and $1.00 in total, by default), so a refused message costs $0. Then it calls `ask()` as an anonymous user and turns the kept claims into Markdown:

```text
ORB-1202 means the arguments are over the payload limit. [1] Store the large data elsewhere and pass a reference. [2]

**Sources**
1. `error-codes`: "The arguments, or a Flow step result, are over [limits] max_payload_kb"
2. `error-codes`: "Store large data elsewhere and pass a reference"
```

Set `ATLAS_SHARE=1` and Gradio prints a public URL that tunnels to your laptop. Gradio says that link lasts up to a week, best effort, so a README that only links it soon points at nothing. Record a 20-second demo of one cited answer and one abstention, and put that in the README.

## The code

This is `respond()` from `atlas/ui/app.py`, one of the starter's three empty functions, solved. `INDEX` is the public snapshot the app loaded at start-up, and `IDK_TEXT` is the "I don't know" reply. `flatten()` turns Gradio's history (a list of parts per message) into the plain strings `ask()` takes.

```python
# script_id: day_034_capstone_r2_ask/respond
# fragment: atlas/ui/app.py in the R2 folder; its tests run it
def respond(message: str, history: list[dict]) -> str:
    """The chat callback: guard, ask() over the public index, then Markdown.
    ask() returns only the claims that checked out: show each kept sentence
    with its source's number, then the numbered sources. With no claims
    left, the reply is IDK_TEXT, with no sources."""
    refusal = guard(message)
    if refusal:
        return refusal                      # refused before any model call: $0
    answer = ask(message, index=INDEX, groups=("public",),
                 history=flatten(history))
    if not answer.claims:                   # every claim struck, or none made
        return IDK_TEXT
    text = " ".join(f"{c.sentence} [{i}]"
                    for i, c in enumerate(answer.claims, 1))
    sources = "\n".join(f'{i}. `{c.doc_id}`: "{c.quote}"'
                        for i, c in enumerate(answer.claims, 1))
    return f"{text}\n\n**Sources**\n{sources}"
```

`main()` passes it to `gr.ChatInterface(fn=respond)`, which draws the chat page. `groups=("public",)` is hard-coded on purpose: the page has no login, so every visitor is anonymous. The struck claims never reach this function, because `ask()` returns only the kept ones.

The whole project is in [the R2 folder](../../releases/r2/). In its `starter/`, fill in `respond()` from this page, then write `run_rag()` and `export_snapshot()`. Run `uv run pytest -q` there until every test passes. The tests use a fake client and hashed vectors, so they need no key and cost $0.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| recall@5 · MRR: vector → hybrid → + rerank | pending | the share of each case's gold pages in the top 5, and 1 ÷ the rank of the first one, over the 20 test cases. Gates ≥ 0.80 · ≥ 0.70 |
| Faithfulness | pending | Day 30's judge on the 30 gold questions: is every kept sentence stated in the sources? Gate ≥ 0.85 |
| $ per answer | pending | answer spend ÷ 35 answer cases (30 gold, 5 unanswerable), from the cost tracker; judge spend excluded |
| Latency (p50 · p95) | pending | wall clock per request over the same 35 cases |
| Known failures | pending | the README lists the kinds to check for, such as a true sentence struck |

`uv run python -m scripts.run_evals` measures every row for one setup, plus the leak probe above (gate: 0 leaks), and exits 1 if any gate fails. The vector and hybrid values come from the same script with the reranker off (`ATLAS_RERANKER=none`), then with vector search only as well (`ATLAS_RETRIEVAL=vector`). The values stay pending until the course records its runs.

Cost: about $0.50 on gpt-6-luna to build the index, run the evals three times and try the demo (illustrative; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A RAG demo's README links a Gradio share link. It worked at launch, but two weeks later readers get an error page. What's the most likely cause?",
   "options": ["The model ID was retired", "Share links are temporary, so the README needs a recorded demo instead", "The index lost its embeddings"],
   "answer": 1, "why": "A Gradio share link tunnels to the app on your machine and lasts up to a week. A short recording keeps working after the link dies."},
  {"q": "A public demo loads the full index, private issues included, and filters every search to public chunks. What change best protects the private text?",
   "options": ["Add a second filter after the search", "Serve a snapshot that holds only public chunks", "Tell the model not to quote private issues"],
   "answer": 1, "why": "A filter is code a later change can break. Text that was never loaded can't leak, whatever the code does."},
  {"q": "You add a reranker to a RAG app, and answers feel better in a few tries. What do you need before you claim it helped?",
   "options": ["recall@5 and MRR on the same test cases, with and without it", "More tries in the demo", "A larger model to compare against"],
   "answer": 0, "why": "A few tries can't tell a real gain from luck. The same test cases, measured before and after, show whether the change moved the numbers."}
]}
```

## Next

R2 answers from the docs, but it can't fetch anything itself, such as an issue's status; [Day 35: Function Calling: The Tool Loop](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md) lets the model call your functions.
