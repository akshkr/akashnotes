# Atlas R2 · Ask

**Day 34.** R2 answers questions about Orbit with sources. It searches docs and issues with hybrid search,
reranks the results and answers from the best few as short claims: each claim is one sentence, the source it
cites and a quote from that source. It strikes any claim whose source wasn't in the prompt or whose quote isn't
in that source, word for word, and says "I don't know" when no claim is left. Anonymous users never see a
maintainer-only issue. A Gradio chat with a share link lets anyone try it, and an eval gate
fails the build when a score drops.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| recall@5: vector → hybrid → + rerank | pending | the share of each case's gold pages found in the top 5 pages, averaged over the test split (20 of `retrieval_queries.jsonl`'s 40 cases). Gate ≥ 0.80 |
| MRR: vector → hybrid → + rerank | pending | 1 ÷ the rank of the first gold page, averaged over the same 20 cases. Gate ≥ 0.70 |
| Faithfulness | pending | Day 30's judge on the 30 gold questions: is every kept sentence stated in the retrieved sources? Gate ≥ 0.85 |
| Correctness · cites a gold page · abstains correctly | pending | a judge against the reference answer; a code check on the cited pages; a code check over 30 + 5 unanswerable questions. Gates ≥ 0.75 · 0.75 · 0.85 |
| $ per answer | pending | generation spend (answers, plus LLM reranking if it's on) ÷ 35 answer cases, from the cost tracker. Judge spend is excluded |
| Latency (p50 · p95) | pending | wall clock per `run_rag()` call over the 35 cases. With n = 35, p95 is set by the two slowest |
| ACL leaks, anonymous | pending | the first 20 issue titles, searched as `("public",)`, top 10 each. Any maintainer-only chunk is a leak. Gate = 0 |
| Demo | pending | a 20-second recording of a cited answer and an abstention. The share link lasts a week at most |

`uv run python -m scripts.run_evals` measures one row of this table. It writes `reports/r2_eval.md` and
`reports/r2_eval.json`, and exits 1 if any gate fails. The "before" columns come from the same script with
`ATLAS_RETRIEVAL=vector ATLAS_RERANKER=none` (vector only) and `ATLAS_RERANKER=none` (hybrid, no rerank).
Name the setup beside each run: model, embedder, backend, reranker and date. The values stay *pending* here
until the course records its runs.

## Known failures

None has been measured yet. These are the kinds the lesson expects, so check for them in `failing_cases`
and `retrieval_misses`:
- **Exact terms on vector-only search.** Embeddings blur identifiers such as `ORB-1202` or
  `max_payload_kb`. BM25 carries those cases, so expect the `exact_term` kind to drop without it.
- **Version mixing.** A question that names no Orbit version can get an answer that mixes the 2.x and 3.x
  defaults.
- **The right answer from the wrong page.** Citing the FAQ instead of the reference page fails
  "cites a gold page" even when the answer is right.
- **A true sentence struck.** A claim whose quote is paraphrased, or that cites a page other than the one that
  says it, is struck even when it's right. The answer loses that sentence, or becomes "I don't know".
- **Answering instead of abstaining.** A question the docs can't answer (Orbit on AWS Lambda, say) can get
  an answer pieced together from nearby pages.
- **Three setups, three scores.** CI runs pgvector over docs and issues, your laptop may run the
  cross-encoder, and the demo serves a MemoryIndex over public docs only. Their scores differ; report each
  as its own row.
- **No R1 records.** Without R1's `issue_records.jsonl`, issue chunks fall back to tracker labels and
  titles, and every number shifts.

## Run it

```bash
cd courses/ai/releases/r2/solution
uv run pytest -q                                   # 45 tests: fake client, hashed vectors; no key, no Postgres, $0
export ORBIT_DATA=../../../datasets/orbit          # pytest sets this for you; the scripts need it
export OPENAI_API_KEY=...                          # build_index, run_evals and the app call the API
uv sync --extra cross-encoder                      # the default reranker (pulls torch), or: export ATLAS_RERANKER=llm
docker compose up -d                               # Postgres + pgvector, for the default pg backend
uv run python -m scripts.build_index               # docs + issues -> pgvector, then snapshots/public
uv run python -m scripts.run_evals                 # the gate: reports/r2_eval.md, exit 1 below a gate
uv run python -m atlas.ui.app                      # the demo at http://127.0.0.1:7860; ATLAS_SHARE=1 to share it
```

What each command needs:
- `pytest` needs nothing. The first run downloads tiktoken's `o200k_base` file once; after that it's cached.
- `build_index` and `run_evals` need the key and Postgres. Without Docker, run
  `uv run python -m scripts.build_index --backend memory`, then
  `ATLAS_INDEX=memory ATLAS_SNAPSHOT=snapshots/all uv run python -m scripts.run_evals`. `snapshots/all` holds
  issue text: never share or deploy it.
- `atlas.ui.app` needs the key and `snapshots/public` (from `build_index`). It loads nothing else, so no issue
  chunk can reach the page. A spend guard caps message length, requests per minute and total spend
  (`ATLAS_DEMO_BUDGET_USD`, default $1.00).
- To use R1's records, point `ATLAS_R1_RECORDS` at R1's output, for example
  `../../r1/solution/out/issue_records.jsonl`.

## Build it yourself

`starter/` is the same project with three functions left empty. Its tests fail until you write them:

| File | Function | What it does |
|---|---|---|
| `atlas/ui/app.py` | `respond()` | the chat callback: guard, `ask()` as an anonymous user, each kept sentence with its numbered source, or "I don't know" |
| `atlas/rag.py` | `run_rag()` | one request: rewrite a follow-up, hybrid search then rerank (ACL inside), answer as claims, keep the ones that check out and strike the rest |
| `atlas/memory_index.py` | `export_snapshot()` | writes only what the given groups may read: the folder the public demo serves |

```bash
cd courses/ai/releases/r2/starter
uv run pytest -q                                   # red until all three functions work
```

Stuck? Compare with `solution/`. Don't edit `starter/` in the repo: `python3 tools/releases.py starters`
regenerates it from `solution/` and `release.toml`.

## What's inside

| File | What it holds | Built on |
|---|---|---|
| `atlas/config.py` | every setting, read from the environment: models, backend, reranker, prices | Days 12, 22, 23, 26, 31 |
| `atlas/llm.py` | the lazy client, cache-aware cost, the cost tracker, p50/p95 | Days 12, 18, 22 |
| `atlas/schemas.py` | `Issue`, `IssueRecord`, `DocChunk`, `Hit`, `Claim`, `Answer` (a list of claims), the loaders | Days 15, 22, 25, 26, 28 |
| `atlas/embed.py` | batched, cached `embed()`, and `hash_embed()` for offline tests | Day 23 |
| `atlas/ingest.py` | docs and issues → chunks with ACL groups; R1 records as metadata and headers; the filter rule | Days 24, 25, 27 |
| `atlas/index.py` | the pgvector `Index`: vector, keyword and hybrid search, array filters | Days 26–27 |
| `atlas/memory_index.py` | the in-memory index (numpy, BM25, RRF) and its snapshots | Days 26–27 |
| `atlas/rerank.py` | the second ranking stage: cross-encoder, Cohere, LLM or none | Day 31 |
| `atlas/rag.py` | `SearchIndex`, `make_index()`, `retrieve()`, context packing, the claim check (`check_claims()`), `run_rag()`, `ask()` | Days 28, 29, 31 |
| `atlas/evals/` | recall@k and MRR; the faithfulness and correctness judges; the abstention and citation checks | Days 23, 29, 30 |
| `atlas/ui/app.py` | the spend guard, history flattening, `respond()`, the Gradio app | Day 34 |
| `scripts/build_index.py` | builds the index, then exports the public snapshot | Day 34 |
| `scripts/run_evals.py` | retrieval, answer and ACL evals → reports, and the gate | Days 22, 29, 30 |
| `tests/` | ACL probes and snapshots; the claim check; `ask()` with a fake client (kept, struck, abstain); `respond()` with a fake `ask()` and once end to end; the gate | Day 19's fake client |
| `compose.yaml` | Postgres 18 with pgvector 0.8.7 | Day 26 |
