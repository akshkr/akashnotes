# Syllabus v3: 100 Days from Software Engineer (or Fresher) to AI Engineer

> **Status: v3, approved by the owner 2026-11-30 (branch `ai-v3`).** v2's days, titles and order are unchanged;
> each day now follows the AI lesson structure in `docs/LESSON_STANDARD.md` §2.2: one main idea, 3–5 steps,
> one code block at the end. The v3 changes are listed at the end.
>
>
> **Sources:**
> - 100 per-day digests (`.restructure/v2/days/`) and the coverage map (`.restructure/v2/coverage.md`)
> - Research in `.restructure/v2/research/`: A (landscape and job signal), B (currency, verified against OpenAI docs and PyPI on 2026-11-06), C (fresher lens)
> - A stress test by three reviewers (fresher, senior engineer, curriculum red-team) in `.restructure/v2/personas/`. What changed is listed at the end.
>
> **Conventions:** "old N" means a day in the current course (see `CURRENT_SYLLABUS.md`). **⚠ verify** marks a claim that `FACTS_PACK` must confirm against live docs before the lesson is written. If it can't be confirmed, it gets dropped.

## Design rules

1. **Order = dependency order.** No day's steps or code use a concept from a later day.
   Forward mentions are pointers only ("we go deeper in Day N").
2. **Evals come back at every stage:**
   - D7: hand-checked comparison
   - D20: first eval set
   - D23: labelled queries
   - D29–30: RAG eval
   - D42–47: the full discipline, before agents
   - D59: agent eval
   - D75: red-team suite
   - D87: eval-gated releases

   Every eval-phase day must show a **measured improvement** (a before/after number).
3. **Security appears where each risk first shows up:**
   - D27: permission-filtered retrieval, in code; D28: a warning on poisoned documents
   - D37: approval gates on the first tool with side effects
   - D68–76: the deep dive
4. **One product, "Atlas", in five releases.**
   - Each release is a tested folder in the repo with `starter/` (2–3 key functions left empty, with failing
     tests) and `solution/`. The capstone page's one code block is one of those functions, so learners wire
     the system themselves; a stuck learner continues from `solution/`.
   - Lesson code stands alone (stand-ins for earlier days' work); the release folders carry the product.
   - Each ships a numbers-first README (eval scores, $/request, p95, known failures) and a 2-minute demo.
5. **Stack:**
   - **Model API:** OpenAI Responses (`client.responses.*`) is primary. Chat Completions appears once (D12), for legacy code and OpenAI-compatible servers. **Anthropic** appears only in D2 and D7.
   - **Agent runtime:** LangGraph (1.x, with OpenAI models) for the capstones. The OpenAI Agents SDK (pre-1.0, pinned) is taught as the alternative (D56, D65).
   - **Tooling:** Gradio for UIs; Python ≥ 3.11 with uv.
   - **Model IDs:** one `MODEL` constant per lesson. Default to the cheapest current model (`gpt-6-luna` ⚠ verify).
   - **Never taught** (retired or closing): the OpenAI Evals platform, Assistants API, Agent Builder, reusable prompt objects, OpenAI self-serve fine-tuning, GPTCache.
6. **Every day declares:**
   - **Type** (concept, decision, capstone, career, setup) and its **Try it** playground, if any
   - **Why** (the problem) and the **Main idea** (the one thing the lesson lands)
   - **How it works** (3–5 steps; decision days: **How to decide**; capstones: **What this release adds** and **The numbers**)
   - **The code** (the one end block; career days: **One example**)
   - **Leaves** (what the v2 lesson taught that this one doesn't, and where it went)
   - **Stops at** (its ceiling, from research A §4) and **Cost** (estimated API spend for its code on the default model)

   No math beyond arithmetic; KaTeX stays off.
7. **Fresher support:**
   - 13 appendix primers outside the 100 days, each tied to a "read before" day.
   - Terms defined before use; a short SWE analogy only where it helps.
   - Sync code first; async is optional until D22.
   - A no-cost way to share every artifact (a Gradio `share=True` link, local, or a free tier where one actually exists; FACTS_PACK serving_ft_prod).
8. **Every hardware- or account-dependent day has a fallback:** Colab for GPUs, local for cloud, file-based for audio.
9. **Each repeated topic has one owner.** The day marked **owns** in its steps teaches it in full. Later days teach only the new part and link to the owner.
10. **No exercise sections.** Practice comes from each lesson's code, playgrounds and quiz, and from the capstones' starter folders.

## Phase map

| # | Phase | Days | Capstone | Why here |
|---|---|---|---|---|
| 0 | Start Here | 1–2 | — | Orientation + a working setup and first call on Day 2 |
| 1 | How LLMs Work | 3–7 | — | The mental model, kept short |
| 2 | Building with LLM APIs | 8–22 | **R1 · D22** | Prompting, the SDK, structured output, reliability, cost, tests, first evals |
| 3 | Retrieval (RAG) | 23–34 | **R2 · D34** | Data access before actions; first UI + free hosting |
| 4 | Tools & MCP | 35–41 | — | Actions, tool design, MCP, workflow patterns (pre-agent) |
| 5 | Evaluation & Observability | 42–47 | — | The #1 skill in job postings (52%); agents need a harness first |
| 6 | Agents | 48–63 | **R3 · D61–62** | Loop → context → planning → LangGraph → HITL → eval; career checkpoint on D63 |
| 7 | Multi-Agent Systems | 64–67 | — | "When not to" comes first |
| 8 | Safety & Security | 68–76 | **R4 · D76** | Threat model → defenses by architecture → red-teaming |
| 9 | Production | 77–90 | **R5 · D89–90** | Serve, UI, deploy, tenants, reliability, cost, monitoring, releases, operations |
| 10 | Open Models & Fine-Tuning (advanced) | 91–96 | — | Self-hosting and fine-tuning on open weights (6% of postings) |
| 11 | Career Launch | 97–100 | — | System design, practical interviews, portfolio, launch |

```mermaid
flowchart LR
  P0[0 Start Here] --> P1[1 How LLMs Work] --> P2[2 Building with LLM APIs]
  P2 --> R1((R1 Extractor<br/>D22))
  P2 --> P3[3 RAG] --> R2((R2 Ask + UI<br/>D34))
  P3 --> P4[4 Tools & MCP] --> P5[5 Evals & Observability]
  P5 --> P6[6 Agents] --> R3((R3 Issue Investigator<br/>D61-62))
  P6 --> P7[7 Multi-Agent] --> P8[8 Safety & Security] --> R4((R4 Triage Pipeline<br/>D76))
  P8 --> P9[9 Production] --> R5((R5 Launch<br/>D89-90))
  P9 --> P10[10 Open Models & FT] --> P11[11 Career]
```

Action tags: **REWRITE** (same topic) · **MERGE** (several old days into one) · **NEW** ·
**REPLACE** (the slot gets a new topic).

---

## Phase 0: Start Here

### D001 · The AI Engineer: Role, Skills & How to Use This Course · `REWRITE`
- **Type:** career
- **Why:** You need a map before the journey: what AI engineers do (vs ML engineers and data scientists), and how your skills transfer.
- **Main idea:** AI engineers build products on top of models, not the models themselves; this course trains that job in 100 short days around one product, Atlas.
- **How it works:** what AI engineers build vs ML engineers and data scientists (table) → a week on the Atlas team → what employers ask for (3 numbers) → how a lesson works (the new shape, as one diagram) → your skills audit.
- **One example:** a filled-in skills audit.
- **Leaves:** the two tracks (switching vs first role) → one line + D63 · "How to read a lesson" (fast path, depth markers) → cut, since those markers are gone · the mindset shift → cut. **It must stop promising 2 hours a day.**
- **Prereqs:** none · **Stops at:** no code · **Cost:** $0
- **From:** old 1.

### D002 · Setup & Your First LLM Call · `NEW`
- **Type:** setup
- **Why:** Every later day runs code, so get a safe, working setup on day one.
- **Main idea:** Set up a safe project (uv, a key that never reaches git, a spend limit), make one call, and read what it cost.
- **How it works:** the toolchain (diagram) → a uv project, plus the Orbit data (clone the course repo; `ORBIT_DATA` points at it) → the key in `.env`, plus a spend limit → the first call → `usage` → dollars.
- **The code:** one `responses.create`; print `output_text`, `usage` and the cost.
- **Leaves:** bad key, no credit, wrong model → a 3-row error → fix table · the Atlas skeleton → cut · `AGENTS.md` → one line pointing to D60 · the Anthropic call → Go deeper · no card yet? a local model via `base_url` → Go deeper, pointing to D91 (some features won't work locally) · the whole-course budget → one line.
- **Prereqs:** D1; primers A1, A2, A5 (status codes) · **Stops at:** SDK internals (D12) · **Cost:** < $0.01
- **From:** old 10 (install/keys), old 1:288.

## Phase 1: How LLMs Work

### D003 · What an LLM Is (and Isn't) · `NEW`
- **Type:** concept
- **Why:** A correct mental model prevents most beginner mistakes, such as expecting facts, determinism or memory.
- **Main idea:** An LLM predicts the next token from patterns in its training text, which is why its answers vary, it has a knowledge cutoff, it forgets between calls, and it can be confidently wrong.
- **How it works:** predict one token by hand (a 4-row probability table) → how models are made: pretraining, then post-training (diagram) → the four consequences, each with a one-line example.
- **When to use it:** good at / bad at (table).
- **The code:** the same prompt three times, plus one question past the cutoff; print the replies.
- **Leaves:** the reusable probe harness → cut.
- **Prereqs:** D2; primer A11a (model words) · **Stops at:** training math; architecture (D5) · **Cost:** < $0.01
- **From:** old 3 (framing).

### D004 · Tokens: How Models Read Text · `REWRITE`
- **Type:** concept · **Try it:** `tokenizer` · **pilot**
- **Why:** Tokens drive cost, context limits and odd failures (spelling, numbers, other languages).
- **Main idea:** Models read, bill and limit text in tokens, not words, so measure text in tokens before you pay for it.
- **How it works:** the shared `_seconds` piece (diagram) → BPE by hand (`low lower lowest`, three merges) → input and output tokens and their two prices → where tokens surprise you (error codes, paths, non-English text).
- **The code:** count one Orbit issue, then all 240, with tiktoken's `o200k_base` (labelled as an approximation) and price them.
- **Leaves:** exact counts from the token-count endpoint → one line · the realistic `count_tokens()` and cost sheet → cut · the unknown-model error → the Watch out.
- **Prereqs:** D2–3 · **Stops at:** implementing or training a tokenizer · **Cost:** ~$0
- **From:** old 2 (texting-shorthand BPE diagram).

### D005 · Inside the Transformer: Attention & Context Windows · `REWRITE`
- **Type:** concept · **Try it:** `context-budget` ✦
- **Why:** Attention explains context limits, "lost in the middle", and why long prompts add latency.
- **Main idea:** Attention lets every token look at every other token, which is why the context window is a fixed budget and long prompts cost more time, more money and some accuracy.
- **How it works:** attention as a fuzzy lookup, by hand (one word, three scores) → the pipeline: tokens → vectors → attention layers → next token (diagram) → the window as a budget: input + output must fit → long context gets slower, pricier (the >272K surcharge) and less reliable (lost in the middle).
- **The code:** a budget check: count a prompt's tokens and test whether it fits with room left for the answer.
- **Leaves:** the KV cache → one line · the multi-needle test → Go deeper · Q/K/V names → Go deeper.
- **Prereqs:** D4 · **Stops at:** matrix math, positional-encoding math · **Cost:** ~$0.05
- **From:** old 3 (fuzzy-join analogy, "your app drops messages" diagram).

### D006 · Controlling Generation: Sampling & Reasoning Effort · `MERGE`
- **Type:** concept · **Try it:** `softmax`
- **Why:** You need to know which generation knobs exist on modern models, and which are now off-limits.
- **Main idea:** Two knobs shape an answer: reasoning effort (how much the model thinks first) and sampling (how each token is picked), which works only at effort `none` and only on some models.
- **How it works:** a distribution by hand (5 tokens) → temperature and top-p reshape it → reasoning models reject sampling settings; effort trades cost and latency for quality → `max_output_tokens` and the `incomplete` status.
- **The code:** one Orbit question at effort none / low / medium; print the answer, tokens, latency and cost.
- **Leaves:** the offline simulators → replaced by the playground · seeded sampling → cut · determinism for tests → one line + D19 · the 400 for `temperature` → the Watch out.
- **Prereqs:** D3–5 · **Stops at:** logit math, beam search, RL training · **Cost:** ~$0.05
- **From:** old 4 (simulators, salvage #3), old 5 (penalties dropped: the Responses API has none).

### D007 · Choosing a Model: Capability, Cost, Latency & Lifecycle · `NEW`
- **Type:** decision · **Try it:** `cost`
- **Why:** Model choice is the biggest lever on cost and quality, and model IDs go stale within a single cohort.
- **Main idea:** Pick the cheapest model and effort that passes your own checks, and read the model ID from config, because models retire.
- **How to decide:** tiers × effort (table) → start cheap; step up only when checks fail (decision diagram) → one issue priced on three tiers, by hand → lifecycle: aliases, snapshots and shutdown dates.
- **The code:** one task on three tiers over 10 hand-checked items; print accuracy, cost and latency.
- **Leaves:** the provider landscape → one table, with Claude as one row · open-weight vs hosted → one line + D91 · benchmarks → cut.
- **Prereqs:** D4, D6 · **Stops at:** benchmark methodology · **Cost:** ~$0.02
- **From:** old 11 (model selection), old 33 (pricing).

## Phase 2: Building with LLM APIs

### D008 · Messages, Roles & Conversation State · `REWRITE`
- **Type:** concept · **Try it:** `flow-stepper`
- **Why:** Roles and statelessness are the foundation of every chat app and agent.
- **Main idea:** The model forgets everything between calls, so every call carries the whole conversation: instructions, the messages so far, and the new input.
- **How it works:** a 3-message conversation by hand → roles: instructions vs developer, user and assistant → the response is a list of output items → carry history yourself (`input += response.output`) → or let the server hold it with `previous_response_id` (still billed).
- **The code:** a 2-turn chat that carries history; print the second answer and each turn's input tokens.
- **Leaves:** the persona CLI chat → cut · the `store` default → one line + D73 · compaction → one line + D49.
- **Prereqs:** D2–7 · **Stops at:** memory (D50), context engineering (D49) · **Cost:** ~$0.02
- **From:** old 6 (stateless diagram, "where does it go" flowchart), old 36.

### D009 · Writing Effective Prompts · `NEW`
- **Type:** concept · **Try it:** `run-compare` ✦ (needs recorded runs)
- **Why:** Clear prompts beat clever tricks. This is the core craft.
- **Main idea:** Brief the model like a new colleague: goal, audience, constraints and output format, in clearly marked sections.
- **How it works:** the vague prompt fails (its output) → rewrite it by hand (the four parts) → mark the sections with tags → templates with variables → one job per prompt.
- **The code:** the vague prompt and the rewrite on the same Orbit issue; print both answers.
- **Leaves:** the template library → cut · measuring the rewrite → one line + D20 · anti-patterns (magic phrases) → the Watch out.
- **Prereqs:** D8 · **Stops at:** automated optimization (D21) · **Cost:** ~$0.02
- **From:** old 6 (templates), old 94 (anti-patterns).

### D010 · Few-Shot Prompting · `REWRITE`
- **Type:** concept
- **Why:** Examples are the fastest way to pin down format, tone and labels.
- **Main idea:** Show the model a few labelled examples and it copies their labels and format more reliably than instructions alone, at a token cost on every call.
- **How it works:** label 4 issues by hand → the prompt shape: instructions, shots, query → choosing and ordering shots → what shots cost.
- **The code:** zero-shot vs 4-shot labels (one shot per label) on 10 held-out Orbit issues; print accuracy and input tokens.
- **Leaves:** dynamic shot selection → one line (pick the shots closest to the query; D23 shows how to measure "closest") · the how-many-shots sweep → Go deeper · when structured outputs replace format examples → one line + D16.
- **Prereqs:** D9; primer A12 (eval metrics basics) · **Stops at:** fine-tuning (D94) · **Cost:** under $0.01
- **From:** old 7.

### D011 · Reasoning: Chain-of-Thought & Reasoning Models · `MERGE`
- **Type:** concept
- **Why:** Know when to prompt a model to "think", and when to just raise its effort setting.
- **Main idea:** For multi-step questions, either ask the model to show its working or raise a reasoning model's effort; on modern models, effort usually wins.
- **How it works:** one problem worked by hand → a CoT prompt at effort `none` → the same problem at higher effort → hidden reasoning tokens bill as output → pull out the final answer.
- **The code:** the same problem three ways (plain, CoT, effort); print each answer, its tokens and its cost.
- **Leaves:** self-consistency (majority vote) → Go deeper · reasoning items across turns → one line.
- **Prereqs:** D6, D10 · **Stops at:** how reasoning models are trained · **Cost:** ~$0.10
- **From:** old 8 (self-consistency, salvage #5), old 9.

### D012 · The OpenAI SDK in Production Code · `MERGE`
- **Type:** concept
- **Why:** Real code needs error handling, timeouts, retries, usage tracking and visibility.
- **Main idea:** Put every model call behind one small function that sets timeouts and retries, turns usage into dollars, and logs the call.
- **How it works:** read one failure by hand (error class → retry or not, table) → timeouts and the SDK's built-in retries → usage → cost (**owns** the cost tracker) → one log line per call; because every call goes through this one function, it's also the one place to swap providers.
- **When to use it:** Responses or Chat Completions? (3 rows: new code; legacy code; OpenAI-compatible servers), with the same call in both shapes.
- **The code:** `complete()` with a timeout and `max_retries`, cost from `usage`, one JSON log line.
- **Leaves:** local tracing with Phoenix → D42 · the async client → one line (the same calls with `await`; primer A4a) and the rest in Go deeper · the local-model `base_url` aside → D91.
- **Prereqs:** D2, D8; primer A4a (optional) · **Stops at:** SDK internals, custom backoff (D84) · **Cost:** ~$0.02
- **From:** old 10 (finish_reason as truncated HTTP, usage → cost), old 11.

### D013 · Streaming Responses · `MERGE`
- **Type:** concept
- **Why:** Streaming is the baseline UX for every chat and agent app.
- **Main idea:** Stream the answer as it's generated, so users see the first words long before the last, and measure that time to first token (TTFT).
- **How it works:** read a stream by hand (an event list) → event types and deltas → TTFT vs total time (a timeline diagram) → keep the full text and usage while streaming → cancel cleanly.
- **The code:** stream one answer; print the deltas, then TTFT, total time and tokens per second.
- **Leaves:** the streaming chat build → cut · three common mistakes → the Watch out (the worst one).
- **Prereqs:** D12; primer A5 · **Stops at:** web transports (D77, D79) · **Cost:** ~$0.02
- **From:** old 12, old 13.

### D014 · Multimodal Inputs: Images, Files & Audio · `REWRITE`
- **Type:** concept
- **Why:** Screenshots, PDFs and voice notes are routine inputs, and native file input changes when you need a parser at all.
- **Main idea:** Send images and PDFs straight to the model as input items, transcribe audio first, and decide per file whether to send it whole or extract its text.
- **How it works:** one image request by hand (the JSON shape) → image tokens and the detail setting → PDFs as `input_file` → audio: transcribe, then prompt.
- **When to use it:** parse it or send it? (table).
- **The code:** a screenshot → a short bug report.
- **Leaves:** fixtures and the compact wrapper → cut · the PDF Q&A build → step only.
- **Prereqs:** D12 · **Stops at:** vision internals, realtime voice (D81) · **Cost:** ~$0.10
- **From:** old 32, old 10 (vision).

### D015 · Pydantic for LLM Apps · `REWRITE`
- **Type:** concept · **Try it:** `schema-check` ✦
- **Why:** Typed, validated data is how model output becomes safe to use.
- **Main idea:** Validate model output with a Pydantic model, so bad data fails loudly at the boundary instead of deep inside your code.
- **How it works:** valid JSON, wrong data (example) → the parts of a model: types, `Field`, validators → coercion, extra keys, missing fields (table) → `Field` descriptions become the schema the model sees.
- **The code:** an `IssueRecord` model checking three JSON strings (one good, two bad); print the errors. No API key.
- **Leaves:** the Atlas schema library → R1 · normalizers → one line · validation tests → cut (today's code already checks good and bad JSON).
- **Prereqs:** D12; primer A3 · **Stops at:** custom core schemas · **Cost:** $0
- **From:** old 14 ("TypeScript of Python", JSON Schema ≈ OpenAPI).

### D016 · Structured Outputs: Native JSON Schema & Extraction · `MERGE`
- **Type:** concept
- **Why:** Native strict schemas make JSON output reliable, and extraction is the most common production LLM task.
- **Main idea:** Give the model a strict JSON Schema and it can only answer in that shape, which makes extraction reliable.
- **How it works:** prompted JSON breaks (example) → the schema the model receives → `responses.parse(text_format=…)` → refusals and the incomplete status → extraction patterns: optional fields, enums, "unknown".
- **The code:** extract an `IssueRecord` from one Orbit issue with `responses.parse`.
- **Leaves:** JSON mode vs structured outputs → one labelled comparison line · strict-mode limits → Go deeper · the Atlas extractor → R1.
- **Prereqs:** D15 · **Stops at:** constrained-decoding internals · **Cost:** ~$0.05
- **From:** old 14 (extraction), old 29 (strict mode, annotated schema).

### D017 · Handling Semantic Failures: Validate, Re-ask, Bound · `REWRITE`
- **Type:** concept
- **Why:** Valid JSON can still be wrong. Catch semantic failures and recover safely.
- **Main idea:** Valid JSON can still be wrong, so check the facts in code, re-ask once or twice with the error as feedback, then stop.
- **How it works:** check one record by hand → which failures deserve a re-ask (table) → re-ask with feedback → cap the attempts → two tiers: SDK retries for the network, re-asks for the content.
- **The code:** a minimal `reliable_extract()`: parse → check → re-ask with feedback, at most twice.
- **Leaves:** measuring the upgrade → one line · the break-it variants → the Watch out.
- **Prereqs:** D16; primer A10 · **Stops at:** network resilience (D84) · **Cost:** under $0.01
- **From:** old 15 (failure → recovery table, feedback-retry sequence).

### D018 · Cost & Latency Engineering: Caching, Batch & Budgets · `REWRITE`
- **Type:** concept · **Try it:** `cost`
- **Why:** Cost and latency decide whether a feature ships.
- **Main idea:** Much of a bill is repeated or needlessly urgent work: cache the unchanging prefix, batch what can wait, and stop any run that exceeds its budget.
- **How it works:** caching savings by hand → how prompt caching works: prefix order, TTL, cache writes (**owns**) → batch and flex for offline jobs → a budget that stops a run.
- **The code:** two calls that share a long prefix; print `cached_tokens` and the saving.
- **Leaves:** effort and tier per task → one line + D07 · latency and p95 → one line + D42 · the caching experiment → the end block.
- **Prereqs:** D7, D12 · **Stops at:** semantic caching and routing (D85) · **Cost:** ~$0.10
- **From:** old 33 (with its caching math fixed).

### D019 · Testing LLM Code · `REWRITE`
- **Type:** concept
- **Why:** Glue code, parsing and retries need tests that don't call the API.
- **Main idea:** Test your glue code without calling the API by swapping the real client for a fake that returns recorded responses.
- **How it works:** one fake by hand → the LLM testing pyramid (diagram) → inject a fake client → recorded-response fixtures → live tests behind a marker.
- **The code:** a small function, a fake client and a pytest test of its retry path.
- **Leaves:** contract and snapshot tests → one line · the GitHub Actions workflow → Go deeper · "what tests can't tell you" → the Next line (D20).
- **Prereqs:** D16–17; primer A9 (includes a first Actions workflow) · **Stops at:** quality evals (D20) · **Cost:** $0
- **From:** old 16 (test table, typed mock factory, tiered CI).

### D020 · Your First Eval Set · `NEW`
- **Type:** concept
- **Why:** Tests check your code; evals check the model's behaviour. Start the habit now.
- **Main idea:** An eval set is an exam with an answer key: fixed cases, simple checks, and a pass rate that must stay above a line.
- **How it works:** grade 3 cases by hand → the parts: cases, checks, pass rate, threshold → checks as small functions (exact, contains, set match, schema, tolerance) → read the failures, not only the score.
- **The code:** 5 cases, 2 checks, a runner that prints the pass rate and exits non-zero below 80%.
- **Leaves:** the CI gate → one line + D47 · running twice to see flakiness → the Watch out.
- **Prereqs:** D16, D19; A12 · **Stops at:** judges, error analysis (D43–46) · **Cost:** ~$0.05/run
- **From:** old 16, old 17 (the Evaluate concept).

### D021 · Prompts as Code & Model Migrations · `MERGE`
- **Type:** concept
- **Why:** Prompts and model IDs change constantly. Version them, and gate changes with evals.
- **Main idea:** Keep prompts and model IDs in versioned files, and change either only when the eval set says the new version is no worse.
- **How it works:** "which prompt shipped?" → a file-based registry (versions and a hash) → model and effort from config → diff two eval reports → the migration drill (**owns**).
- **The code:** load prompt v1 and v2 from files, run both on 3 typed-in cases, print the diff.
- **Leaves:** the lock file → one line · DSPy → Go deeper · "every number traces back" → cut.
- **Prereqs:** D9, D20 · **Stops at:** production A/B testing (D87) · **Cost:** ~$0.10
- **From:** old 94 (PromptRegistry), old 17 (DSPy, as a section).

### D022 · Capstone R1: The Extractor · `REWRITE`
- **Type:** capstone
- **Why:** Assemble Phase 2 into a tested, evaluated pipeline.
- **Main idea:** R1 turns Orbit's docs and issues into typed, checked records, and proves it with numbers.
- **What this release adds:** load → extract (parse + re-ask) → validate → records + report (diagram); running many extractions at once with a semaphore (timeline diagram).
- **The code:** the async extract loop with a semaphore (primer A4b moves to "read before D22").
- **The numbers:** field accuracy, $ per 1,000 docs, p95.
- **Leaves:** the package files, tests and eval runner → the R1 folder in the repo · concurrency by hand → the timeline diagram.
- **Prereqs:** D8–21; primer A4b · **Stops at:** serving (D77) · **Cost:** ~$0.50
- **From:** old 18 (ETL bridge, pipeline flowchart, semaphore batch; fixes its multi-file `script_id` bug).

## Phase 3: Retrieval (RAG)

### D023 · Embeddings & Semantic Similarity · `MERGE`
- **Type:** concept · **Try it:** `embedding`
- **Why:** Embeddings let software compare meaning, which powers search, RAG, dedup and routing.
- **Main idea:** An embedding turns text into a vector, so texts that mean similar things sit close together and you can search by meaning.
- **How it works:** three arrows by hand (cosine of 2-D vectors) → the embeddings API: dimensions, batching, cost → cosine on normalized vectors → check it on your data: a few labelled queries and hit@k.
- **The code:** embed 6 Orbit doc snippets and 2 queries; print each query's best match and its cosine.
- **Leaves:** dot product and L2 → one line · caching embeddings → cut · the 20-query set → step 4 shrinks to 3 queries; D29 grows it.
- **Prereqs:** D12; primers A6, A12 · **Stops at:** training embedders · **Cost:** ~$0.02
- **From:** old 19 ("hash for meaning"), old 20 ([1,1] vs [2,2] demo), old 21.

### D024 · Ingesting Documents: Parsing PDFs, HTML & More · `REWRITE`
- **Type:** concept
- **Why:** Parsing quality caps RAG quality.
- **Main idea:** Retrieval can only find what parsing kept, so turn each document into clean text that keeps its headings, tables and metadata.
- **How it works:** 9 lines of HTML by hand (junk vs content) → Markdown first → HTML without the junk → PDFs: text, tables, pages → scans: OCR or send the file (D14).
- **When to use it:** choosing a parser (table).
- **The code:** `load_document()` for Markdown and HTML; print the sections with their metadata.
- **Leaves:** `load_corpus()` → cut · PDF library details → the step.
- **Prereqs:** D14 · **Stops at:** writing parsers · **Cost:** ~$0
- **From:** old 24 (with its newline bug fixed).

### D025 · Chunking Strategies · `REWRITE`
- **Type:** concept · **Try it:** `chunker` ✦
- **Why:** Chunking decides what retrieval can find.
- **Main idea:** Cut documents into small, self-contained chunks, because one vector per page blurs its meaning and retrieval returns chunks, not pages.
- **How it works:** cut 12 sentences by hand → fixed size, by tokens, with overlap → split on structure (headings) → a contextual header on each chunk → compare chunkers with hit@k (a 3-row result table).
- **The code:** a token-aware chunker on one Orbit doc; print the chunk count and the first chunk with its header.
- **Leaves:** semantic chunking → Go deeper.
- **Prereqs:** D4, D23, D24 · **Stops at:** late chunking · **Cost:** ~$0.05
- **From:** old 25 (before/after diagram, markdown-header chunker; fixes its overlap bugs).

### D026 · Vector Search with pgvector · `MERGE`
- **Type:** concept
- **Why:** Vector search is just a table with a vector column and `ORDER BY distance LIMIT k`. pgvector is the default production vector store.
- **Main idea:** Vector search is a database table with a vector column, queried with `ORDER BY distance LIMIT k`.
- **How it works:** three rows by hand → the table and the distance operator → an HNSW index to make it fast → upserts by content hash, filters by metadata.
- **When to use it:** pgvector vs a dedicated vector database (3 rows).
- **The code:** create the table, insert 5 chunks with typed-in vectors, query the top 3 (*needs Postgres from compose*).
- **Leaves:** IVFFlat → one line · three common errors → the Watch out.
- **Prereqs:** D23, D25; primers A7 (read during D23–25), A8 (read the day before) · **Stops at:** ANN internals · **Cost:** ~$0.05
- **From:** old 22 ("indexed column ranked by similarity", HNSW table), old 23 (content-hash dedup).

### D027 · Hybrid Search: Keywords + Vectors · `MERGE`
- **Type:** concept
- **Why:** Vectors miss exact terms such as error codes and names.
- **Main idea:** Run keyword search and vector search side by side and merge their rankings, because vectors miss exact terms like `ORB-1301`.
- **How it works:** vectors miss an error code (example) → keyword search → fuse two lists by hand with RRF → filter by permissions before ranking (**owns** ACL filters).
- **When to use it:** when keyword-only wins (2 rows).
- **The code:** BM25 scores over 6 chunks plus typed-in vector ranks → drop the chunks this user may not see → RRF → the fused top 3.
- **Leaves:** Postgres `tsvector` details and "not true BM25" → one line · proving the ACL with two users → the Watch out.
- **Prereqs:** D26 · **Stops at:** learned sparse retrieval (aside) · **Cost:** $0 (no model call)
- **From:** old 22 (hybrid search, with its LEFT JOIN bug fixed), old 23.

### D028 · Building the RAG Pipeline: Grounded Answers with Citations · `REWRITE`
- **Type:** concept · **Try it:** `grounding` · **pilot**
- **Why:** The core pattern: retrieve, assemble, answer, cite.
- **Main idea:** Answer only from retrieved text, cite every claim with a quote, check the quotes in code, and say "I don't know" when none survive.
- **How it works:** retrieve (the 3 chunks) → pack the prompt: rules, tagged sources, the question; stop adding sources when the token budget is spent → answer with citations (sentence | quote) → check every quote (the struck row) → say "I don't know".
- **The code:** 5 typed-in Orbit chunks → `responses.parse(Answer)` → quote check → print the answer or "I don't know".
- **Leaves:** the context budget → one line in step 2 · ACL filters → D27 · the poisoned doc → the Watch out + D69 · follow-up questions → one sentence in step 1 (rewrite a follow-up into a standalone question first), details in Go deeper · the helper kit and exercises → cut.
- **Prereqs:** D16, D27 · **Stops at:** agentic retrieval (D52) · **Cost:** ~$0.05
- **From:** old 26 (RAG as dependency injection), old 62 (poisoned-doc diagram), old 67 ("filter by authorization, then rank").

### D029 · Evaluating Retrieval · `MERGE`
- **Type:** concept · **Try it:** `rank-metrics` ✦
- **Why:** Most bad RAG answers are retrieval failures. Measure before tuning.
- **Main idea:** Measure whether retrieval finds the right chunks (recall@k, MRR) before tuning anything, because most bad answers start there.
- **How it works:** score one ranking by hand → recall@k and MRR → grow the labelled set → which failed: retrieval, ranking or generation? (decision diagram).
- **The code:** recall@5 and MRR over 5 labelled queries with typed-in rankings.
- **Leaves:** precision@k and NDCG → Go deeper · three ways to get a wrong number → the Watch out.
- **Prereqs:** D23, D28 · **Stops at:** IR research metrics · **Cost:** ~$0.02
- **From:** old 92 (harness, diagnosis tree; fixes its recall@k claim), old 23 ("answer key as unit test").

### D030 · Evaluating RAG Answers · `MERGE`
- **Type:** concept
- **Why:** A faithful answer and a relevant answer are different things.
- **Main idea:** Grade an answer on separate questions (is it faithful to the sources? does it answer what was asked?), because the right pages can still give a wrong answer.
- **How it works:** grade 3 answers by hand → the four questions → a binary faithfulness judge → with or without a reference answer.
- **The code:** a faithfulness judge on 3 typed-in (answer, sources) pairs; print pass/fail and the reason.
- **Leaves:** DeepEval and RAGAS → one line · the eval suite → cut.
- **Prereqs:** D20, D28 · **Stops at:** judge validation (D46) · **Cost:** ~$0.10
- **From:** old 60, old 58 (RAG judge).

### D031 · Improving Retrieval: Reranking & Contextual Retrieval · `MERGE`
- **Type:** concept · **Try it:** `rank-metrics` ✦
- **Why:** These are the highest-leverage fixes, once you can measure.
- **Main idea:** Two fixes for the right chunk that isn't found or isn't first: add a line of context to each chunk before indexing, and re-sort a wide shortlist with a slower, smarter model.
- **How it works:** re-sort 4 candidates by hand → a cross-encoder reranker → contextual retrieval (a sticky note on every chunk) → what each step bought (a ladder table).
- **The code:** rerank 8 typed-in candidates with a small cross-encoder; print the order before and after.
- **Leaves:** three reranker backends → one line · multi-query and HyDE → Go deeper · contextual retrieval's cost → one line.
- **Prereqs:** D29 · **Stops at:** training rerankers · **Cost:** ~$0.30
- **From:** old 92 (reranking), old 26 (multi-query).

### D032 · Long Context vs RAG & Managed Retrieval · `NEW`
- **Type:** decision · **Try it:** `context-budget` ✦
- **Why:** Sometimes the right answer is "don't build RAG at all".
- **Main idea:** Before building RAG, check whether pasting the whole corpus (with caching) or a hosted `file_search` answers well enough for less work.
- **How to decide:** three ways: the whole manual, the right pages, a librarian (diagram) → price one question each way, by hand → the decision table (corpus size, change rate, cost, accuracy).
- **The code:** 3 questions answered with long context and with `file_search` (**owns**); print cost and right/wrong.
- **Leaves:** lost in the middle → one line + D05 · losing the cache → the Watch out.
- **Prereqs:** D18, D29 · **Stops at:** vendor-specific tuning · **Cost:** ~$0.50
- **From:** old 26 (RAG vs long-context flowchart).

### D033 · RAG over Structured Data: Text-to-SQL, Tables & Graphs · `NEW`
- **Type:** concept
- **Why:** Much business data lives in databases, not documents.
- **Main idea:** For questions that count or filter, have the model write SQL as structured output, and run it only through a read-only, checked executor.
- **How it works:** write the query by hand → SQL as structured output → a safe executor in layers: read-only, SELECT-only check, row limit, no `ATTACH` → run it and answer from the rows.
- **The code:** `ask_sql()` over Orbit's SQLite database; print the SQL, the check result and the rows.
- **Leaves:** table QA → one line · GraphRAG → Go deeper · "measured end to end" → cut.
- **Prereqs:** D16, D28; A7 · **Stops at:** ontology design · **Cost:** ~$0.05
- **From:** old 27 (GraphRAG, now a section).

### D034 · Capstone R2: Ask, a RAG Assistant with a UI · `REWRITE`
- **Type:** capstone
- **Why:** Turn Phase 3 into a measured, cited assistant that other people can try.
- **Main idea:** R2 is a cited RAG assistant with a UI, measured before and after each retrieval fix.
- **What this release adds:** ingest → hybrid → rerank → cite (diagram); the permission-filtered demo; a Gradio front end with a share link, plus a short recorded demo for the README, because share links are temporary.
- **The code:** the ~20-line Gradio front end wired to `ask()`.
- **The numbers:** recall@5 and MRR before/after, faithfulness, $ per answer.
- **Leaves:** the pipeline code → the R2 folder in the repo.
- **Prereqs:** D22–33 · **Stops at:** exposing it as a tool (D40), production serving (D77) · **Cost:** ~$0.50
- **From:** old 34 (now built from the phase's own pieces), old 86 (Gradio basics).

## Phase 4: Tools & MCP

### D035 · Function Calling: The Tool Loop · `MERGE`
- **Type:** concept · **Try it:** `flow-stepper`
- **Why:** Tools let a model act and fetch live data. They're the building block of every agent.
- **Main idea:** The model never runs your code: it asks for a tool call, your code runs it and sends the result back, until the model answers.
- **How it works:** one tool call by hand (the JSON) → the function tool definition → the loop: `function_call` → run → `function_call_output` → steering with `tool_choice` → cap the loop.
- **The code:** one tool (`search_issues` over 5 typed-in issues) and the loop, capped at 5 turns.
- **Leaves:** the calculator tool → cut · the realistic version (caps, usage, call log) → cut.
- **Prereqs:** D12, D16 · **Stops at:** autonomous agents (D48) · **Cost:** ~$0.05
- **From:** old 28 (sequence diagram, max rounds), old 30, old 35 (AST calculator).

### D036 · Designing Tools: Schemas, Strict Mode & Descriptions · `MERGE`
- **Type:** concept
- **Why:** Tool quality affects reliability more than prompts do.
- **Main idea:** Tools are the model's only interface to your system, so give them clear names, strict schemas, short descriptions and errors the model can act on.
- **How it works:** read a strict schema by hand → from a Pydantic model to a tool → the design checklist (table) → measure with a tool-choice eval (a before/after result).
- **The code:** a Pydantic model → a strict tool; one call that shows the model picking it with valid arguments.
- **Leaves:** the `@tool` decorator and `dispatch()` → the capstones · strict mode's limits → the Watch out.
- **Prereqs:** D20, D35 · **Stops at:** tool search over huge toolsets (aside) · **Cost:** ~$0.10
- **From:** old 29 (Pydantic → JSON Schema table).

### D037 · Robust Tool Execution: Parallel Calls, Errors & Approvals · `REWRITE`
- **Type:** concept
- **Why:** Real tools time out, fail and have side effects.
- **Main idea:** Real tools are slow, fail and change things, so run them in parallel with timeouts, return errors the model can act on, and ask before any side effect.
- **How it works:** timelines by hand (serial vs parallel) → timeouts that return → error envelopes: transient vs permanent → approval before side effects.
- **The code:** 3 stand-in tools run in parallel with timeouts (one fails); print the envelopes; one `post_comment` waits for approval.
- **Leaves:** the lethal trifecta → the Watch out + D68 · the realistic executor → the capstones (R3's `dispatch()` and envelopes).
- **Prereqs:** D17, D35; primer A4b · **Stops at:** sandboxing (D72) · **Cost:** ~$0.05
- **From:** old 31 (transient/permanent taxonomy, dead-letter-queue bridge; fixes its timeout bug).

### D038 · Built-in Tools: Web Search & Code Interpreter · `NEW`
- **Type:** decision
- **Why:** Hosted tools cover common needs without any infrastructure.
- **Main idea:** For web search and running code, the provider's hosted tools often beat building your own, when their cost and limits fit.
- **How to decide:** one web-search response read by hand (call + citations) → hosted vs your own tool (table) → mixing hosted tools with yours.
- **The code:** one call with web search; print the answer, its citations and the cost line.
- **Leaves:** the code interpreter → one step · programmatic tool calling → cut (it was "verify or drop").
- **Prereqs:** D35 · **Stops at:** computer use (D72) · **Cost:** ~$0.20
- **From:** new.

### D039 · MCP: Connecting to Tool Servers · `REPLACE` (moved from old 95)
- **Type:** concept
- **Why:** MCP is to tools what LSP is to editors: one protocol, many clients and servers.
- **Main idea:** MCP is a standard socket for tools: a server written once works in any MCP-aware app.
- **How it works:** a conversation by hand (list tools → call tool) → hosts, clients and servers; tools, resources and prompts → transports: stdio and Streamable HTTP → your own Python client → a remote server through the Responses API, with approvals (the request shape, ≤10 lines).
- **The code:** a Python MCP client that starts a ~6-line stand-in stdio server, lists its tools and calls one. No API key.
- **Leaves:** the hosted `tools=[{"type": "mcp", …}]` call → the shape in step 5 · bridging MCP tools into your loop → cut · registry and trust → the Watch out.
- **Prereqs:** D35–36 · **Stops at:** JSON-RPC internals; OAuth (D74) · **Cost:** $0 (no model call)
- **From:** old 95 (N×M diagram, client parts), updated to MCP SDK v2.

### D040 · Building an MCP Server · `REPLACE` (moved from old 95)
- **Type:** concept
- **Why:** Wrapping your systems as MCP servers makes them usable from any agent or IDE.
- **Main idea:** Wrap your system as a small MCP server whose tools are read-only by default and check every input.
- **How it works:** design the contract by hand (names, arguments, errors) → the first server → validation and actionable errors → read-only by default → test it from a Python client.
- **The code:** a server with `search_docs` over 5 typed-in chunks, called once from an in-process client.
- **Leaves:** the Atlas server (`search_docs`) → R3's `atlas/mcp_server.py` · versioning → one line · remote hosting → D74's Go deeper.
- **Prereqs:** D34, D39 · **Stops at:** auth servers · **Cost:** $0 (no model call)
- **From:** old 95 (server, `safe_path`; fixes its writable-SQL issue).

### D041 · Workflow Patterns: Chaining, Routing & Parallelization · `NEW`
- **Type:** decision
- **Why:** Most "agent" problems are better solved with a fixed workflow.
- **Main idea:** Most "agent" problems are better solved by a fixed workflow where your code decides the steps: chain, route, run in parallel, or loop with an evaluator.
- **How to decide:** one issue by hand → the five patterns (one small diagram each; **owns** evaluator–optimizer) → workflow or agent? (decision diagram).
- **The code:** an issue router: classify → route to one of two prompts → one evaluator check.
- **Leaves:** the measured router → one line · one mega-prompt → the Watch out.
- **Prereqs:** D16, D35; A4a · **Stops at:** agents (D48), LLM-decided supervisors (D66) · **Cost:** ~$0.10
- **From:** old 50 (patterns).

## Phase 5: Evaluation & Observability

### D042 · Tracing & Observability in Depth · `MERGE`
- **Type:** concept
- **Why:** You can't debug or evaluate what you can't see. D12 logged single calls; now you trace whole systems.
- **Main idea:** A trace is an itemised receipt for one request: a tree of spans showing every model call, tool call and retrieval step with its time, tokens and cost.
- **How it works:** nest spans by hand → traces, spans and OpenTelemetry → auto-instrument with Phoenix and OpenInference → spans to numbers: p50, p95, cost per request → fix one hotspot.
- **The code:** local Phoenix tracing around two nested calls (*needs the Phoenix service*).
- **Leaves:** GenAI semantic conventions → one small table · backends → one line · the dashboard → cut.
- **Prereqs:** D12, D34, D41; A10 · **Stops at:** writing exporters · **Cost:** ~$0.05
- **From:** old 56, old 57.

### D043 · Building Eval Datasets: Golden, Synthetic & Production · `NEW`
- **Type:** concept
- **Why:** The dataset *is* the eval. Coverage and labels matter more than metrics.
- **Main idea:** The dataset is the eval: cover the situations users actually bring, by mixing a small golden set, synthetic cases built from dimensions, and real samples.
- **How it works:** a dataset as a test plan: dimensions × personas (table) → synthetic cases from the grid → filter, dedupe, ground → real cases from Orbit issues → label and version.
- **The code:** 6 synthetic cases from a 2 × 3 grid with structured output, deduped; print them.
- **Leaves:** the labelling workflow → one line · the slice baseline → one line.
- **Prereqs:** D20, D29 · **Stops at:** benchmark construction · **Cost:** ~$0.20
- **From:** old 77 (synthetic generation, from the eval angle).

### D044 · Error Analysis: From Traces to Failure Modes · `NEW`
- **Type:** concept
- **Why:** Good evals come from looking at real failures, not from generic metrics.
- **Main idea:** Read real failures, name what went wrong, and count the names; fix the most frequent, most harmful mode first.
- **How it works:** read a trace like a bug report → open notes → a taxonomy (**owns** the method) → rank by frequency × impact → turn the top mode into a yes/no check.
- **The code:** tally typed-in notes into failure modes and rank them. No API key.
- **Leaves:** sampling strategies → one line · fix and measure → one line (the result).
- **Prereqs:** D42, D43 · **Stops at:** qualitative-research methods · **Cost:** ~$0.10
- **From:** old 47 (failure modes).

### D045 · LLM-as-Judge · `REWRITE`
- **Type:** concept
- **Why:** Open-ended quality needs a grader that scales.
- **Main idea:** When code can't check quality, use a model as the grader: one judge per failure mode, a yes/no verdict, and a reason.
- **How it works:** the anatomy of a judge prompt (shape) → yes/no beats a 1–5 scale → one judge per mode vs one judge for everything → pairwise: which version is better?
- **The code:** two yes/no judges, one for each of D44's top two failure modes, over the same 3 answers; print each verdict and reason.
- **Leaves:** cost-tiered judging → one line · judges in the runner → cut.
- **Prereqs:** D16, D44 · **Stops at:** fine-tuned judges · **Cost:** ~$0.20
- **From:** old 58 (pairwise comparison).

### D046 · Trusting Your Judge · `REWRITE`
- **Type:** concept · **Try it:** `judge-agreement` ✦
- **Why:** An unvalidated judge is just another opinion.
- **Main idea:** A judge is only useful once you've measured how often it agrees with human labels, on passes and on failures.
- **How it works:** grade the grader by hand (a 2 × 2 table) → agreement, TPR, TNR → label 30 cases blind → test for position bias (swap) → fix the judge and re-measure on held-out labels.
- **The code:** agreement, TPR and TNR from two typed-in label lists. No API key.
- **Leaves:** kappa and confidence intervals → Go deeper · the agreement report → cut.
- **Prereqs:** D45; A12 · **Stops at:** psychometrics · **Cost:** ~$0.10
- **From:** old 59 (position-swap test, anchors, kappa worked example 7/10 → 0.615).

### D047 · Evals in CI: Regression Gates at Scale · `NEW`
- **Type:** concept
- **Why:** Evals only protect you if they block bad changes. R2 already has a basic gate; now make it robust.
- **Main idea:** Turn evals into a CI gate that blocks regressions, with repeats for flaky cases and caching to keep each run cheap.
- **How it works:** a gate as a smoke alarm → a fast suite on each PR, the full suite nightly (the workflow file's shape, ≤10 lines of YAML) → flakes: repeat and quarantine → cost: cache and sample → a diff comment people read.
- **The code:** a gate script that compares a run's pass rate with the baseline (typed-in results) and exits non-zero on a drop.
- **Leaves:** the full workflow (secrets, caching) → Go deeper · Promptfoo → one line · gating a model migration → one line + D87.
- **Prereqs:** D19, D21, D45 · **Stops at:** building an eval platform · **Cost:** ~$0.10/run
- **From:** old 16 (tiered CI), old 94 (regression).

## Phase 6: Agents

### D048 · Your First Agent: The Loop, Stop Conditions & Budgets · `MERGE`
- **Type:** concept · **Try it:** `flow-stepper` · **pilot**
- **Why:** An agent is a loop in which the model picks the next step. Build it by hand so frameworks never feel like magic.
- **Main idea:** An agent is a loop in which the model picks the next tool until it's done, and your code stops it on steps, time, tokens or errors.
- **How it works:** one run by hand (a sequence diagram) → the loop → five stop conditions (state diagram) → budgets → return a partial result, not a crash.
- **The code:** a ~25-line loop with 2 tools over typed-in Orbit issues, `max_steps` and a token budget; print the steps.
- **Leaves:** tracing each step → one line + D42 · the 5-issue scoreboard → one line · the realistic agent → the capstones.
- **Prereqs:** D35–37, D42 · **Stops at:** frameworks (D53+) · **Cost:** ~$0.10
- **From:** old 35 (rubber-duck framing), old 37 (StopConditionChecker, graceful shutdown).

### D049 · Context Engineering · `NEW`
- **Type:** concept · **Try it:** `context-budget` ✦
- **Why:** Long-running agents fail because their context gets polluted, not because the model is weak.
- **Main idea:** Keep the agent's context small and relevant: count what fills it, reserve room for the answer, and clear or compact old tool results.
- **How it works:** a budget by hand → count before you cut → clear old tool results → fetch by reference → compaction (summarize).
- **When to use it:** which strategy when (table).
- **The code:** a `ContextManager` that clears all but the last 2 tool results; print tokens before and after. No API key.
- **Leaves:** server-side compaction → one line · broken call/result pairs → the Watch out.
- **Prereqs:** D5, D48 · **Stops at:** framework memory APIs · **Cost:** ~$0.10
- **From:** old 46 (zone-budget diagram, trimming with an output reserve), old 6 (SummarizingConversationManager), old 36.

### D050 · Memory for Agents · `MERGE`
- **Type:** concept
- **Why:** Useful agents remember the right things across sessions, and forget the rest.
- **Main idea:** Save only what will help a future run (facts, preferences, outcomes) and recall it by search, instead of keeping everything.
- **How it works:** what to keep, by hand → short-term vs long-term → remember and recall (search) → write memories safely: no secrets or PII, and deletable.
- **The code:** a SQLite memory store: remember 4 items, recall the top 2 for a new issue.
- **Leaves:** summarized memory → one line · "remember everything" → the Watch out · the repeat-issue measurement → one line.
- **Prereqs:** D26, D49 · **Stops at:** comparing memory products · **Cost:** $0 (no model call)
- **From:** old 46, old 44 (memory parts).

### D051 · Planning & Re-planning · `NEW`
- **Type:** concept
- **Why:** Multi-step tasks go better with an explicit plan that adapts when steps fail.
- **Main idea:** For multi-step tasks, have the model write the plan as data, run it step by step, and re-plan only when a step fails.
- **How it works:** a plan by hand → the plan as data (a schema) → execute it → re-plan on failure.
- **When to use it:** plan, loop, or just higher effort? (table).
- **The code:** `make_plan()` with structured output → run stand-in steps, one fails → `replan()`; print each step.
- **Leaves:** plan vs loop, measured → one line.
- **Prereqs:** D11, D48 · **Stops at:** tree search / MCTS · **Cost:** ~$0.15
- **From:** new.

### D052 · Agentic RAG: Search as a Tool · `NEW`
- **Type:** concept
- **Why:** Hard questions need several searches, with reasoning between them.
- **Main idea:** Give retrieval to the agent as a tool, so it can search again with a better query when the first results don't answer the question.
- **How it works:** a two-hop question by hand → search as a tool → when to stop searching → the deep-research pattern (diagram).
- **When to use it:** agentic vs classic RAG (table, with the measured result).
- **The code:** a search tool over 6 typed-in chunks inside a small loop; print both queries and the answer.
- **Leaves:** adding the web → one line + D38 · proving the fixes offline → cut.
- **Prereqs:** D31, D38, D48 · **Stops at:** search-engine internals · **Cost:** ~$0.30
- **From:** new.

### D053 · LangGraph I: Graphs, State & Routing · `MERGE`
- **Type:** concept
- **Why:** Explicit graphs give you control when the loop needs structure. LangGraph is the capstone runtime.
- **Main idea:** LangGraph turns the agent loop into an explicit graph of nodes, edges and shared state, which gives you control when the loop needs structure.
- **How it works:** your loop is already a state machine (diagram) → nodes, edges and state (reducers in one sentence) → conditional edges for routing → `create_agent` for the standard case.
- **The code:** a 2-node `StateGraph` (model → tools) with a conditional edge, run on one issue.
- **Leaves:** `Command` routing → one line · parity with the D48 loop → cut.
- **Prereqs:** D48; primer A3 (`TypedDict`/`Annotated`) · **Stops at:** LangGraph platform · **Cost:** ~$0.10
- **From:** old 41 (loop vs state machine diagram, reducers), old 42, old 43.

### D054 · LangGraph II: Durable Execution, Checkpoints & Time Travel · `MERGE`
- **Type:** concept
- **Why:** Production agents must survive restarts, pick up where they left off, and be debuggable step by step.
- **Main idea:** Save the agent's state after every step so a crashed run resumes where it stopped, and make every side effect safe to run twice.
- **How it works:** a crash on paper → checkpointer + `thread_id` → resume → idempotent side effects (**owns**) → replay and fork.
- **The code:** a SQLite checkpointer; run, crash at step 2, resume with the same `thread_id`; print the steps.
- **Leaves:** picking a checkpointer → one line · the time-travel drill → Go deeper.
- **Prereqs:** D53 · **Stops at:** checkpoint internals · **Cost:** ~$0.10
- **From:** old 44, old 45 ("thread_id = save-game slot"; fixes its `update_state` errors).

### D055 · Human-in-the-Loop: Approvals, Edits & Feedback · `MERGE`
- **Type:** concept · **Try it:** `flow-stepper`
- **Why:** High-stakes actions need a human checkpoint, and human feedback improves agent output.
- **Main idea:** Pause the agent before a risky action, let a person approve, edit or reject it, and resume from exactly that point.
- **How it works:** three outcomes by hand → `interrupt()` and `Command(resume=…)` → risk-based gates (deny on timeout) → an audit log.
- **The code:** a tiny graph that pauses before `post_comment`, then resumes with an edited approval.
- **Leaves:** feedback and revisions → one line · "the node runs twice" → the Watch out.
- **Prereqs:** D37, D54 · **Stops at:** workflow-engine products · **Cost:** ~$0.05
- **From:** old 69 (with/without HITL flowchart), old 70 (deny by default), old 71, old 72.

### D056 · The OpenAI Agents SDK · `REPLACE` (old 96 Claude Agent SDK)
- **Type:** concept
- **Why:** OpenAI's agent SDK packages the loop, tools, handoffs, guardrails, sessions and tracing.
- **Main idea:** The Agents SDK packages the loop, tools, sessions, guardrails and tracing; put it behind a thin adapter so its changes don't spread through your code.
- **How it works:** one turn by hand → `Agent` and `Runner` → sessions, guardrails and approvals (table) → tracing on by default → the adapter.
- **When to use it:** your loop vs the SDK vs LangGraph (table).
- **The code:** the D48 agent as an SDK `Agent` with one tool, run with `Runner.run_sync`.
- **Leaves:** testing without a key → one line · the managed Agents API → one line.
- **Prereqs:** D48, D53 · **Stops at:** SDK internals · **Cost:** ~$0.10
- **From:** old 96 (loop and triage patterns).

### D057 · The Agent Framework Landscape · `MERGE`
- **Type:** decision
- **Why:** You'll meet many frameworks at work. Know what each one automates, and when to use none.
- **Main idea:** Choose a framework by what it automates and what it hides; often your own small loop is enough.
- **How to decide:** the comparison table, seven rows → lock-in and debuggability → a decision diagram.
- **The code:** the same 3-case task through your D48 loop and the D56 SDK agent; print pass rate, steps, tokens and lines of code.
- **Leaves:** PydanticAI (and `TestModel` testing) → one table row · dependency injection → one line · four silent defaults → the Watch out.
- **Prereqs:** D53, D56, D19 · **Stops at:** deep dives into extra frameworks · **Cost:** ~$0.05
- **From:** old 38, old 39, old 40 (DI/TestModel), old 53–55 (as rows).

### D058 · Debugging Agents · `REWRITE`
- **Type:** concept
- **Why:** Agents fail in new ways: loops, wrong tools, lost context, hallucinated arguments.
- **Main idea:** Debug an agent by reading its trace like a flight recording: name the failure, fix one thing, and turn it into a test.
- **How it works:** one run by hand → the failure catalogue (table: loops, wrong tool, lost context, bad arguments) → a loop detector → replay and a minimal repro → the bug becomes a test.
- **The code:** `detect_failures()` over a typed-in trace (repeated calls, an unknown tool). No API key.
- **Leaves:** three broken runs → one table.
- **Prereqs:** D42, D44, D54 · **Stops at:** framework internals · **Cost:** ~$0.10
- **From:** old 47 (failure flowchart, AgentTrace).

### D059 · Evaluating Agents · `REWRITE`
- **Type:** concept
- **Why:** Checking only the final answer misses bad paths. Agents need trajectory evals.
- **Main idea:** Grade the agent's path, not only its answer: which tools it called, in what order, in how many steps, at what cost.
- **How it works:** one case by hand → trajectory checks → a process judge, used carefully → repeats and pass^k → the suite and its gate.
- **The code:** trajectory checks over a typed-in trace: the expected tools, a step limit, a forbidden tool.
- **Leaves:** simulated users → Go deeper.
- **Prereqs:** D45–47, D48 · **Stops at:** benchmark construction · **Cost:** ~$0.30/run
- **From:** old 61.

### D060 · Coding Agents & Agent Skills · `NEW`
- **Type:** concept
- **Why:** Coding agents are now part of everyday engineering work. Use them well, and package your team's know-how as skills.
- **Main idea:** Treat a coding agent like a fast junior with amnesia: a scoped task, written rules (`AGENTS.md`) and tests first, then review every diff.
- **How it works:** one task by hand → guardrails first: tests and `AGENTS.md` → run the agent, review the diff → permission modes → Agent Skills (`SKILL.md`).
- **The code:** a `SKILL.md` for the Atlas repo (a file, not Python).
- **Leaves:** trust boundaries → the Watch out.
- **Prereqs:** D2, D19, D48 · **Stops at:** building a coding-agent product · **Cost:** varies (a tool subscription is optional)
- **From:** new.

### D061 · Capstone R3, Part 1: The Atlas Issue Investigator · `REWRITE`
- **Type:** capstone
- **Why:** Assemble Phase 6 into a durable, traced agent that does real work.
- **Main idea:** R3 is a LangGraph agent that takes a new Orbit issue, searches the docs, past issues and the web, and writes a cited diagnosis.
- **What this release adds:** the architecture: docs search through Atlas's own MCP server (D40), the tools, the checkpointer (diagram); one case file by hand.
- **The code:** assembling the graph.
- **The numbers:** on the 5-issue smoke set: success, steps, $ per issue.
- **Prereqs:** D38, D40, D47, D48–60 · **Stops at:** multi-agent (D64) · **Cost:** ~$0.50
- **From:** old 48 (fixes the missing checkpointer and the multi-file `script_id` bug).

### D062 · Capstone R3, Part 2: Durable, Evaluated, Shippable · `NEW`
- **Type:** capstone
- **Why:** An agent is only portfolio-grade when you can prove it works.
- **Main idea:** An agent is shippable when it survives a crash, asks before risky steps, and is gated by trajectory evals in CI.
- **What this release adds:** crash and resume; approvals, shown stopping an injected issue's write (D55's gate; the full defence is D69); two CI tiers (diagram).
- **The code:** the trajectory-eval gate.
- **The numbers:** trajectory pass rate, $ per issue, p95.
- **Prereqs:** D61 · **Stops at:** — · **Cost:** ~$0.50
- **From:** old 48.

### D063 · Career Checkpoint · `REWRITE`
- **Type:** career
- **Why:** Turn three releases into career assets while your momentum is high.
- **Main idea:** Turn R1–R3 into proof an employer can check: re-score your audit, map the releases to job requirements, and write bullets backed by numbers.
- **How it works:** re-score the audit → map a real posting to what you built → from project to bullet → when to start applying: switching roles vs a first role (2-row table; freshers start a DSA plan now).
- **One example:** a resume bullet, before and after.
- **Leaves:** the DSA plan's details → one line + link · the 30-day application plan → one line.
- **Prereqs:** D62 · **Stops at:** interview prep (D97–98) · **Cost:** $0
- **From:** old 49 (stale facts fixed).

## Phase 7: Multi-Agent Systems

### D064 · Multi-Agent Systems: When (Not) to Use Them · `REWRITE`
- **Type:** decision
- **Why:** Multiple agents add cost and new ways to fail. Use them only when they pay off.
- **Main idea:** Split work across agents only when isolating context pays for the extra cost and the new ways to fail; otherwise keep one agent.
- **How to decide:** count tokens by hand (one agent vs a manager and two helpers) → four ways to wire agents (diagram) → context isolation, the real benefit (**owns**) → how multi-agent systems fail → the decision table.
- **The code:** one Atlas task done by one agent and by two; print tokens, cost and success.
- **Prereqs:** D41, D62 · **Stops at:** swarm research · **Cost:** under $0.02
- **From:** old 50 (topology chooser).

### D065 · Handoffs & Agents-as-Tools · `MERGE`
- **Type:** concept
- **Why:** These are the two building blocks behind most production multi-agent systems.
- **Main idea:** Agents cooperate in two ways: a handoff transfers the conversation to a specialist; an agent-as-tool is consulted and hands back an answer.
- **How it works:** transfer vs consult (two sequence diagrams) → one issue traced by hand → typed handoff contracts → guardrails at the boundary.
- **When to use it:** handoff, agent-as-tool, or plain code routing (table).
- **The code:** an Agents SDK triage agent with one handoff and one agent-as-tool.
- **Leaves:** the Atlas triage team → R4.
- **Prereqs:** D41, D56, D64 · **Stops at:** A2A internals · **Cost:** ~$0.20
- **From:** old 51 (routing), old 96 (handoffs).

### D066 · Supervisor & Parallel Workers with LangGraph · `MERGE`
- **Type:** concept
- **Why:** A supervisor with parallel workers is the workhorse orchestration shape. Here an **LLM decides** the fan-out; in D41, code did.
- **Main idea:** A supervisor model decides which workers to run; they run in parallel on private state, and a join step merges their findings.
- **How it works:** trace the state by hand → supervisor, `Send` and join → shared vs private state → budgets and partial results.
- **The code:** a LangGraph fan-out to 3 stand-in workers and a join.
- **Leaves:** supersteps → one line · the measured comparison → one line.
- **Prereqs:** D53, D64 · **Stops at:** distributed execution · **Cost:** ~$0.30
- **From:** old 51 (LangGraph), old 55 (DAG diagram).

### D067 · Debate, Consensus & Multi-Agent Operations · `MERGE`
- **Type:** concept
- **Why:** Debate sometimes beats a single strong model, and multi-agent systems need discipline on cost and tracing.
- **Main idea:** Several agents voting or debating can beat one model on hard judgments, but only if you measure it and cap each agent's budget.
- **How it works:** voting by hand → debaters, rounds and a judge → budgets and spans for many agents.
- **When to use it:** when debate pays (table).
- **The code:** three votes and a majority on one issue; print tokens and cost.
- **Leaves:** A2A → Go deeper · the debate engine → cut.
- **Prereqs:** D59, D66 · **Stops at:** A2A protocol details · **Cost:** ~$0.40
- **From:** old 52.

## Phase 8: Safety & Security

### D068 · Threat Modeling LLM Applications · `NEW`
- **Type:** concept
- **Why:** Security starts with knowing what can go wrong in *your* architecture.
- **Main idea:** Draw how data flows through your app, mark where untrusted text meets private data and actions, and list the threats at each boundary.
- **How it works:** four questions → a data-flow diagram with trust boundaries → the lethal trifecta, component by component → excessive agency → a threat register (table).
- **The code:** none; the threat register is the artifact.
- **Leaves:** the OWASP lists → one table of the top items · regulation basics → one line.
- **Prereqs:** D62 · **Stops at:** formal security frameworks · **Cost:** $0
- **From:** new.

### D069 · Prompt Injection: Attacks & Defenses by Design · `REWRITE`
- **Type:** concept · **Try it:** `attack-defence` ✦
- **Why:** Injection can't be fully fixed inside the model. Defend with architecture.
- **Main idea:** A model can't reliably tell instructions from data, so filters won't stop injection; defend by design: separate privileges, scope tools, and keep untrusted text away from actions.
- **How it works:** a three-line injection → direct vs indirect: where text gets in → why filters fail → defences by design: quarantine (dual-LLM), tool scoping.
- **The code:** a stand-in RAG agent fooled by a poisoned doc, then the quarantine fix; print both runs.
- **Leaves:** the attack set and its success rate → one line + D75.
- **Prereqs:** D28, D37, D68 · **Stops at:** jailbreak research · **Cost:** under $0.01
- **From:** old 62 (canary lab).

### D070 · Guardrails & Moderation · `MERGE`
- **Type:** concept
- **Why:** Input and output policy checks are a standard production layer.
- **Main idea:** Check what comes in and what goes out (moderation, topic and policy checks), and decide in advance what happens when a check fires.
- **How it works:** four messages, three checks, by hand → the guardrail layer (diagram) → the moderation API → thresholds → on-fail choices, with their latency and cost.
- **The code:** an input check with the moderation API and an output topic check; print the verdicts.
- **Leaves:** guardrail frameworks → one table row each · building the full layer → cut.
- **Prereqs:** D68 · **Stops at:** training safety classifiers · **Cost:** ~$0.05
- **From:** old 63, old 64.

### D071 · Safe Output Handling · `NEW`
- **Type:** concept
- **Why:** Model output is untrusted input to your UI, your database and your shell.
- **Main idea:** Treat model output as untrusted input to whatever shows or runs it: escape it for HTML, allowlist links and images, and never pass it raw to SQL or a shell.
- **How it works:** a toy XSS that fires → escaping by hand → sources, sinks and encodings → markdown-image exfiltration → other sinks.
- **The code:** `safe_markdown()`: escape, and drop images from non-allowlisted hosts; print before and after.
- **Prereqs:** D68 · **Stops at:** general web security · **Cost:** $0
- **From:** old 63.

### D072 · Sandboxing Code & Computer-Use Agents · `MERGE`
- **Type:** concept
- **Why:** Agents that run code, or drive a browser or desktop, need real isolation.
- **Main idea:** Run model-written code in a disposable container with no network, no secrets and hard limits, and give computer-use agents the same walls plus approvals.
- **How it works:** six attacks, six controls (table) → the parts of a sandbox → a locked-down container → prove the isolation with tests → computer-use agents: risks and approvals.
- **The code:** `run_untrusted()` with `docker run` limits, and a test that the network is blocked (*needs Docker*).
- **Leaves:** hosted isolation → one line · the log-analyst build → cut.
- **Prereqs:** D38, D55, D68; A8 · **Stops at:** microVM internals · **Cost:** ~$0.20
- **From:** old 65 (`run_code_in_sandbox`), old 66 (fixes its host-mount and key-in-sandbox anti-patterns).

### D073 · Privacy & PII · `REWRITE`
- **Type:** concept
- **Why:** Personal data (PII) enters through documents, prompts, logs and caches.
- **Main idea:** Personal data copies itself into prompts, logs, caches, embeddings and traces, so redact it at the door and know how to erase it everywhere.
- **How it works:** one email, five copies (diagram) → redact one sentence by hand → detect and redact with Presidio → `store=False` and retention (**owns**) → erasure across every store.
- **When to use it:** mask before embedding or after retrieval? (table).
- **The code:** Presidio redaction of an Orbit issue containing an email and a phone number.
- **Prereqs:** D28, D42 · **Stops at:** legal compliance programs · **Cost:** ~$0
- **From:** old 67 (PII-flow diagram).

### D074 · Least Privilege, Secrets & Securing MCP · `NEW`
- **Type:** concept
- **Why:** Agents act with your credentials, so scope those credentials tightly.
- **Main idea:** Give every tool and agent only the credentials and scopes its job needs, so a hijacked agent can do little harm.
- **How it works:** a scope matrix by hand → who holds which credential → three MCP attacks: confused deputy, token passthrough, tool poisoning → a server that checks token scopes.
- **The code:** a scope check that allows or denies each tool call from a typed-in token.
- **Leaves:** reaching the server remotely (OAuth) → Go deeper · secrets rotation → one line.
- **Prereqs:** D40, D68; primer A5 (OAuth) · **Stops at:** building an IAM system · **Cost:** ~$0
- **From:** old 66 (secrets).

### D075 · Red-Teaming & Security Tests in CI · `NEW`
- **Type:** concept
- **Why:** Attackers iterate, so your tests have to as well.
- **Main idea:** Turn known attacks into a test suite that runs on every change and fails the build when an attack starts working again.
- **How it works:** three cases by hand → a security suite: attacks, an oracle, a pass rule → the oracle: how you know an attack worked (a canary token) → gates and reports in CI.
- **The code:** a pytest suite of 3 injection cases against a stand-in pipeline, with a canary-token oracle.
- **Leaves:** Promptfoo's red-team mode → one line · generating attacks → one step.
- **Prereqs:** D47, D69–74 · **Stops at:** adversarial ML · **Cost:** ~$0.30/run
- **From:** new.

### D076 · Capstone R4: The Atlas Triage Pipeline · `REWRITE`
- **Type:** capstone
- **Why:** Combine multi-agent design, evals and security into a system that **takes real actions** on untrusted input.
- **Main idea:** R4 triages untrusted issues with several agents, and takes real actions only after approval, exactly once.
- **What this release adds:** guard → investigate → triage → draft → approve → act (diagram); the measured single- vs multi-agent case.
- **The code:** approve, then act exactly once.
- **The numbers:** red-team pass rate, triage accuracy, $ per issue.
- **Prereqs:** D64–75 · **Stops at:** deployment (D77+) · **Cost:** ~$1
- **From:** old 73 (now genuinely uses the R3 agent and a graph).

## Phase 9: Production

### D077 · Serving LLM Apps with FastAPI · `REWRITE`
- **Type:** concept
- **Why:** AI features need a real API.
- **Main idea:** Serve the assistant behind an async API that streams tokens and agent events over SSE, with timeouts, cancellation and health checks.
- **How it works:** the first endpoint → lifespan and the async client → SSE streaming (**owns**) → cancellation and timeouts → health and readiness.
- **The code:** a FastAPI app whose `/ask` streams SSE (from a stand-in generator).
- **Leaves:** the sync client in an async handler → the Watch out · streaming agent events → one line · testing without a key → cut.
- **Prereqs:** D13, D76; primers A4b, A5 · **Stops at:** generic FastAPI · **Cost:** ~$0.05
- **From:** old 83 (fixes sync clients in async handlers).

### D078 · Async Jobs & Long-Running Work · `MERGE`
- **Type:** concept
- **Why:** Some LLM work can't finish inside one request.
- **Main idea:** Work that outlives a request becomes a job: submit it, get an ID, poll for the result, and make it safe to retry.
- **How it works:** the dry-cleaning ticket → background mode (**owns**) → your own queue: Redis + RQ (**owns** Redis basics, now one step) → submit/poll API → idempotent jobs.
- **When to use it:** background mode, your own queue, or batch? (table).
- **The code:** background mode: create with `background=True`, then poll until it's done.
- **Leaves:** webhooks → one line · polling too fast → the Watch out.
- **Prereqs:** D54, D77; A8 · **Stops at:** queue tuning · **Cost:** ~$0.10
- **From:** old 84.

### D079 · Chat UIs & Streaming Transports · `MERGE`
- **Type:** concept
- **Why:** Users judge AI products by their interface.
- **Main idea:** Build the chat UI on your API, pick SSE or WebSockets by whether traffic flows one way or both, and render model output safely.
- **How it works:** radio vs phone call: SSE vs WebSockets → a Gradio chat on the API → render markdown, tool steps and citations safely (D71) → stop buttons and cancellation.
- **The code:** a Gradio 6 chat streaming from a stand-in endpoint.
- **Leaves:** the WebSocket endpoint → one shape · Streamlit → one line.
- **Prereqs:** D71, D77 · **Stops at:** React (optional TypeScript primer A13) · **Cost:** ~$0.05
- **From:** old 85, old 86, old 88.

### D080 · Generative UI · `REWRITE`
- **Type:** concept
- **Why:** Agents can return interfaces, not just text.
- **Main idea:** Let the model return typed UI components through tool calls, which your app checks against a registry before rendering, instead of returning prose.
- **How it works:** the menu and the kitchen → tool call → component props → a registry that validates → streaming components.
- **The code:** one component (`IssueCard`) as a tool; validate its props; render it to HTML.
- **Leaves:** MCP Apps and ChatKit → one line.
- **Prereqs:** D77, D79 · **Stops at:** a full React app · **Cost:** ~$0.05
- **From:** old 87 (fixes its unescaped HTML).

### D081 · Voice & Realtime Agents · `NEW`
- **Type:** concept
- **Why:** Voice is a growing interface with tight latency budgets.
- **Main idea:** Voice agents live or die by latency: a chained speech-to-text → model → speech pipeline is simple but slower; speech-to-speech is faster but harder to control.
- **How it works:** where the seconds go (timeline) → a chained turn → speech-to-speech with the Realtime API → turn-taking and interruption → tools in a voice agent.
- **When to use it:** chained vs speech-to-speech (table).
- **The code:** a chained turn on an audio file: transcribe → answer → speak (a Realtime session with audio output, since the old TTS models retire 2027-01-06); print each stage's time. May run past 30 lines; the writer checks.
- **Prereqs:** D14, D77, D79 · **Stops at:** signal processing, telephony · **Cost:** ~$0.20
- **From:** old 32 (audio).

### D082 · Containerize & Deploy with CI/CD · `MERGE`
- **Type:** concept
- **Why:** Ship it where users can reach it, automatically.
- **Main idea:** Package the app as a small, non-root image with no secrets inside, and let CI deploy it only after the eval gate passes.
- **How it works:** a first Dockerfile → what goes wrong: bloat, root, baked-in secrets → multi-stage and non-root → config and secrets from the environment → CI/CD with an eval step.
- **When to use it:** choosing a managed platform (table).
- **The code:** the multi-stage Dockerfile (not Python).
- **Leaves:** the compose stack → one shape · rollbacks → one line + D87.
- **Prereqs:** D19, D47, D77; A8 · **Stops at:** Kubernetes · **Cost:** $0–5 (platform)
- **From:** old 89, old 93, old 97 (compose healthcheck, `render.yaml`).

### D083 · Auth, Multi-Tenancy & Usage Quotas · `NEW`
- **Type:** concept
- **Why:** Real users mean per-user limits, isolated data and abuse controls.
- **Main idea:** One customer must never read another's data or spend their budget, so authenticate every call, key every store by tenant, and meter tokens per tenant.
- **How it works:** front doors, mailboxes and meters → API keys done right (hashed, scoped) → the tenant-keying checklist (**owns**) → per-tenant rate limits and token quotas: reserve, then settle → cost attacks.
- **The code:** a token quota that reserves then settles in Redis, atomically, so every replica sees the same count (*needs Redis from compose*).
- **Leaves:** proving isolation with tests → one line · derived-store leaks → the Watch out.
- **Prereqs:** D27, D73, D77, D78; A5 · **Stops at:** identity providers · **Cost:** $0
- **From:** old 68 (rate-limit parts).

### D084 · Reliability: Backoff, Fallbacks & LLM Gateways · `MERGE`
- **Type:** concept · **Try it:** `resilience` ✦
- **Why:** Providers have outages and rate limits; your service shouldn't go down with them.
- **Main idea:** Retry only what can succeed, with backoff and jitter; stop calling a failing provider with a circuit breaker; and fall back to a degraded mode instead of failing.
- **How it works:** retries can make outages worse (timeline) → backoff that respects `Retry-After` → the circuit breaker (state diagram; **owns**) → fallbacks and degraded modes.
- **When to use it:** SDK retries, your own policy, or an LLM gateway? (3 rows)
- **The code:** a retry policy and a circuit breaker around a flaky stand-in; print the timeline.
- **Leaves:** client-side rate limiting → one line · chaos testing → D90's drill · gateways → the When to use it table · supply-chain safety (the compromised LiteLLM releases) → the Watch out.
- **Prereqs:** D17, D77; A10 · **Stops at:** SRE theory · **Cost:** ~$0.05
- **From:** old 90 (CircuitBreaker), old 68 (failure map).

### D085 · Caching & Cost Optimization at Scale · `MERGE`
- **Type:** concept
- **Why:** At scale, small savings per request become real money.
- **Main idea:** At scale, the cheapest call is one you skip or send to a smaller model: reuse answers to near-identical questions, and escalate to a bigger model only when a check fails.
- **How it works:** where the money goes → a semantic cache: the threshold vs the risk of wrong answers (**owns**) → tenant-safe and versioned → routing with escalation (**owns**) → a cost report and one budget guard.
- **The code:** a semantic cache over typed-in vectors; on a miss, a stand-in cheap model answers and escalates when a check fails; print hits, misses and which model answered.
- **Leaves:** measuring the router → one line.
- **Prereqs:** D18, D78, D83 · **Stops at:** custom cache infrastructure · **Cost:** ~$0.20
- **From:** old 91 (threshold vs risk table), old 33 (routing flowchart), old 82 (routing).

### D086 · Monitoring, Online Evals & Feedback Loops · `NEW`
- **Type:** concept · **Try it:** `drift`
- **Why:** Quality drifts after launch. You need to detect it and learn from users.
- **Main idea:** After launch, sample live traffic, score it with checks that need no answer key, collect user feedback, and alert on quality, cost and latency.
- **How it works:** one event per request → the metrics that matter → online evals without answer keys → capturing feedback → alerts people don't ignore → replay: logged requests become dataset cases and a replay set (**owns** traffic replay).
- **The code:** `evaluate_alerts()` over a typed-in window of events; print which alerts fire.
- **Leaves:** the full replay script → one line · the dashboard → cut.
- **Prereqs:** D42–47, D82 · **Stops at:** building an observability vendor · **Cost:** ~$0.20
- **From:** old 72 (feedback), old 57 (dashboards).

### D087 · Shipping Changes Safely · `NEW`
- **Type:** concept
- **Why:** Prompt and model changes are deploys, and should be treated like them.
- **Main idea:** Treat a prompt or model change as a deploy: gate it with evals, release it to a small slice behind a flag, watch the canary, and be ready to roll back in seconds.
- **How it works:** how a company ships a change (diagram) → flags with stable bucketing → a canary on replayed traffic → rollback → the migration playbook at scale (**owns**).
- **The code:** a feature flag with hash bucketing, and the canary go/no-go check.
- **Leaves:** shadow traffic and A/B tests → one line · bucketing mistakes → the Watch out.
- **Prereqs:** D21, D47, D86 · **Stops at:** experimentation statistics · **Cost:** ~$0.20
- **From:** old 94 (A/B).

### D088 · Operating AI Systems: Incidents, Runbooks & Migrations · `NEW`
- **Type:** concept
- **Why:** "What pages you, and what do you do?" Operations is where trust is earned.
- **Main idea:** Keep Atlas safe and online when things break or change: a runbook and a kill switch for each AI failure, and embedding migrations with no downtime.
- **How it works:** the incident lifecycle → the AI incident catalogue: outage, quality drop, cost spike, injection (table) → kill switches every replica sees (**owns**) → a runbook → a zero-downtime embedding migration: dual-write, backfill, cutover (**owns**).
- **The code:** a kill switch read from a shared store on every request (a dict stands in).
- **Leaves:** game day → Go deeper · deprecations → one line.
- **Prereqs:** D84–87 · **Stops at:** general SRE · **Cost:** ~$0.20
- **From:** new.

### D089 · Capstone R5, Part 1: Integrate & Harden · `REWRITE`
- **Type:** capstone
- **Why:** Bring the Phase 9 pieces together into one system.
- **Main idea:** R5 wires R2–R4 into one product behind auth, quotas, a streaming UI, caching, resilience and tracing, and runs it on staging.
- **What this release adds:** one request traced by hand (sequence diagram); the composition root.
- **The code:** the composition root: settings → services → app.
- **The numbers:** integration tests passing, staging p95 and $ per request.
- **Prereqs:** D77–88 · **Stops at:** — · **Cost:** ~$1
- **From:** old 97 (fixes its hardcoded `API_URL`, heuristic cost estimate and missing tracing).

### D090 · Capstone R5, Part 2: Launch & Prove It · `NEW`
- **Type:** capstone
- **Why:** A launch is proven by numbers.
- **Main idea:** Prove the launch with numbers: a load test within rate limits, a provider-outage drill, SLOs, and an honest cost per request.
- **What this release adds:** capacity on paper → the load test → the chaos drill (**owns** the load-test harness) → SLOs and error budgets.
- **The code:** the load-test summary.
- **The numbers:** p95, error budget, $ per request.
- **Prereqs:** D89 · **Stops at:** multi-service scale · **Cost:** ~$1–5
- **From:** old 97.

## Phase 10: Open Models & Fine-Tuning (advanced)

### D091 · Open-Weight Models & Local Inference · `MERGE`
- **Type:** concept
- **Why:** Privacy, offline use and cost sometimes call for running models yourself.
- **Main idea:** Run an open-weight model locally with Ollama, and point the same OpenAI SDK at it by changing `base_url`.
- **How it works:** why run it yourself (table) → open weights in plain words, and their licences (a column per model; ⚠ verify each) → will it fit? (tag → size) → the `base_url` swap → local embeddings mean re-indexing.
- **The code:** the OpenAI client with `base_url` set to Ollama; one call (*needs Ollama*).
- **Leaves:** R2 on your laptop → one line.
- **Prereqs:** D12, D29; primer A11b · **Stops at:** architecture differences · **Cost:** $0
- **From:** old 74, old 75 (part 2, deduplicated).

### D092 · Quantization & Hardware Sizing · `REWRITE`
- **Type:** concept
- **Why:** Quantization decides what fits on your machine, and at what quality.
- **Main idea:** Quantization stores weights in fewer bits so a model fits your memory; measure on your own evals how much quality each level costs.
- **How it works:** rounding numbers by hand (8-bit vs 4-bit) → read a GGUF name → the sizing rule: parameters × bits ÷ 8, plus overhead → Q4 vs Q8 on the eval → the cliff at Q2.
- **The code:** a sizing calculator for 3 models × 3 levels. No API key.
- **Leaves:** making your own quant with llama.cpp → Go deeper · AWQ and GPTQ → one line.
- **Prereqs:** D91 · **Stops at:** quantization algorithms · **Cost:** $0
- **From:** old 75 (its KV cache/PagedAttention OS-paging analogy is kept for D93).

### D093 · Serving Open Models with vLLM (elective) · `REWRITE`
- **Type:** concept · **Try it:** `capacity`
- **Why:** vLLM is the default engine for self-hosted, high-throughput serving.
- **Main idea:** A serving engine like vLLM keeps the GPU busy by batching requests continuously, so throughput climbs with concurrency until memory runs out.
- **How it works:** static vs continuous batching by hand (timeline) → PagedAttention, the intuition → start a server → a concurrency sweep → self-hosting vs API: the cost math.
- **The code:** an async concurrency sweep against an OpenAI-compatible server (*needs a GPU or llama-server*).
- **Prereqs:** D91–92 · **Stops at:** multi-node and tensor-parallel serving · **Cost:** $0 (Colab)
- **From:** old 76 (OS-paging analogy).

### D094 · Should You Fine-Tune? Decision & Data · `MERGE`
- **Type:** decision
- **Why:** Fine-tuning is rarely the first fix, and the data decides whether it succeeds.
- **Main idea:** Fine-tune only after prompting, structured outputs and RAG have failed on your evals, and only with enough clean, leak-free examples.
- **How to decide:** the decision ladder (diagram) → what fine-tuning changes and what it can't → the anatomy of one training example → how much data, and leakage.
- **The code:** labelled history → JSONL training examples, with a leakage check. No API key.
- **Prereqs:** D43, D91 · **Stops at:** RLHF/DPO math · **Cost:** ~$0.30
- **From:** old 78 (decision flowchart, "LoRA = monkey-patching"), old 77.

### D095 · Hands-On LoRA Fine-Tuning · `MERGE`
- **Type:** concept
- **Why:** One real fine-tuning run demystifies the whole process.
- **Main idea:** LoRA trains a small add-on to a frozen model, so a fine-tune fits a free GPU and the result is about a hundred megabytes, not gigabytes.
- **How it works:** count the parameters by hand → attach an adapter → the hyperparameters that matter (table) → the run and its loss curve.
- **Leaves:** export to GGUF for Ollama → one line.
- **The code:** the Unsloth + TRL training setup and call (*needs a GPU; Colab*).
- **Prereqs:** D92, D94; A11b · **Stops at:** multi-GPU training · **Cost:** $0 (Colab)
- **From:** old 78, old 79.

### D096 · Evaluating, Shipping & Distilling Small Models · `MERGE`
- **Type:** concept
- **Why:** A fine-tune is only "better" if your evals say so. Distillation plus routing is how small models pay for themselves.
- **Main idea:** A small model ships only if it beats the baseline on your evals at lower cost, decided by an explicit go/no-go gate.
- **How it works:** a fair race: the same cases for both → baseline, candidate, gate → strict schema vs fine-tune → distillation from a strong teacher.
- **The code:** `go_no_go()` over typed-in eval results (accuracy, cost, latency).
- **Leaves:** the optional R5.1 routing → one line · the teacher model's terms of use (some forbid training on outputs; ⚠ verify) → the Watch out.
- **Prereqs:** D47, D85, D95 · **Stops at:** distillation research · **Cost:** under $0.10
- **From:** old 80, old 81, old 82.

## Phase 11: Career Launch

### D097 · AI System Design Interviews · `MERGE`
- **Type:** career
- **Why:** System design is where AI-engineering interviews are won.
- **Main idea:** Answer an AI system-design question by first turning the vague request into a testable goal, then designing the pipeline, the evals and the trade-offs.
- **How it works:** the six-step framework (diagram) → the eval-first spec → back-of-envelope numbers.
- **One example:** a docs-assistant design, worked end to end.
- **Leaves:** worked designs 2 and 3 → Go deeper (one) and cut (one) · the scoring rubric → a table.
- **Prereqs:** D90 · **Stops at:** non-AI system design · **Cost:** $0
- **From:** old 98 (system design).

### D098 · Practical Interviews: Coding, Take-Homes & DSA · `MERGE`
- **Type:** career, **with one code block**
- **Why:** Practical rounds test whether you can build, quickly and cleanly.
- **Main idea:** Practical rounds test whether you can build a small, correct LLM feature quickly while explaining your choices.
- **How it works:** what's tested → three katas (extract, tool loop, RAG) → talking while you type → take-home trade-offs → STAR stories from R1–R5.
- **One example:** kata 2, the tool loop from memory, as the code block.
- **Leaves:** negotiation → one line · the DSA track → one line.
- **Prereqs:** D97 · **Stops at:** a full DSA course (described, not linked) · **Cost:** ~$0.10
- **From:** old 98.

### D099 · Building Your Portfolio · `REWRITE`
- **Type:** career
- **Why:** Proof beats claims.
- **Main idea:** A portfolio proves skill with numbers and a demo anyone can run: a numbers-first README per release, and one clear write-up.
- **How it works:** proof beats claims → one system, five releases → the numbers-first README → runs from a cold clone.
- **One example:** the R2 README.
- **Leaves:** standalone repos → one line · GitHub and LinkedIn → one line.
- **Prereqs:** D90 · **Stops at:** personal branding · **Cost:** $0
- **From:** old 99.

### D100 · Launch: Your Next 90 Days · `REWRITE`
- **Type:** career
- **Why:** Learning AI engineering doesn't stop at Day 100.
- **Main idea:** Pick one specialization and a 90-day plan with weekly outputs, so learning continues as shipped work.
- **How it works:** the final audit → choosing a specialization (table) → staying current: a few sources, one habit → the job-search plan.
- **One example:** a 90-day plan.
- **Prereqs:** D99 · **Stops at:** — · **Cost:** $0
- **From:** old 100 (presentation drill; dated recommendations refreshed).

## Capstone storyline: "Atlas", one product in five releases

**Corpus:** the **Orbit dataset** (`datasets/orbit/`, specified in `DATASET_SPEC.md`). Orbit is
a *fictional* open-source Python background-jobs library. The dataset provides its docs, about
240 issues (with duplicates, PII, injection and multilingual fixtures), a SQLite DB, eval seeds,
and a local mock tracker. Atlas is the assistant learners build for Orbit's maintainers. Learners
may swap in their own domain.

| Release | Day | What it adds | Reuses | Proof in its README |
|---|---|---|---|---|
| R1 Extractor | D22 | docs/issues → typed records; tests; eval gate | — | field accuracy, $/1k docs, p95 |
| R2 Ask | D34 | RAG with citations; hybrid + rerank; evals; **Gradio UI on free hosting** | R1 records as metadata | recall@5/MRR before and after, ACL demo, demo URL |
| R3 Issue Investigator | D61–62 | LangGraph agent: new issue → cited diagnosis; durable; HITL; trajectory evals | docs search via its MCP server (D40) | crash-resume demo, trajectory pass rate, $/issue |
| R4 Triage Pipeline | D76 | multi-agent pipeline that *acts* (label, dedupe, draft a reply) behind approval; guardrails; red-team CI | R3 as the investigator | single- vs multi-agent justification, red-team pass rate |
| R5 Launch | D89–90 | API, UI, auth/quotas, deploy, monitoring, eval-gated releases, runbooks | R2–R4 | load test, chaos drill, SLOs, $/request |

## Appendix primers (outside the 100 days)

| # | Primer | Read before |
|---|---|---|
| A1 | Terminal, Git & GitHub | D1 |
| A2 | Project setup & secrets (uv, `.env`, billing limits) | D2 |
| A3 | Python for this course (type hints incl. `TypedDict`/`Annotated`, dataclasses, decorators, generators) | D12 (and D53) |
| A4a | Async Python I: `await` and `gather` | D12 (optional); required by D22 |
| A4b | Async Python II: semaphores, timeouts, cancellation, `async for` | D22, D37, D77 |
| A5 | HTTP, JSON & APIs (status codes, SSE/WebSockets, **OAuth basics**) | D2 (status codes), D13, D39 |
| A6 | NumPy & vectors | D23 |
| A7 | SQL & Postgres (incl. upserts) | during D23–25 |
| A8 | Docker & compose basics | the day before D26 |
| A9 | pytest (incl. a first GitHub Actions workflow) | D19 |
| A10 | Backend & production vocabulary (three named sections, not whole books) | D12 |
| A11a | Model words: parameters, training vs inference | D3 |
| A11b | Training vocabulary: loss, learning rate, epochs, VRAM | D91 |
| A12 | **Eval metrics basics** (accuracy, precision/recall, confusion matrix, agreement) | D10 |
| A13 | **TypeScript for AI engineers** (optional: Agents SDK in JS, a streaming UI) | D79 |

Each primer is about one page and ends with a 5-question self-check. The base scope and
resources are in `research/C_fresher.md`.

## What was removed or reduced, and why

| Old day(s) | Topic | Outcome | Reason |
|---|---|---|---|
| 5, 9, 11, 13, 20, 21, 30, 37, 42, 43, 45, 57, 66, 70–72, 75 (part 2), 80, 86, 88 | Part-2 days and duplicates | merged | flagged as thin or redundant by both the old and new digests |
| 17 | DSPy | a section in D21 | 3% of postings; needs evals first |
| 27 | GraphRAG | a section in D33 | niche |
| 39, 53–55 | LlamaIndex, CrewAI (×3) | comparison rows in D57 | 0 of 320 postings |
| 40 | PydanticAI | a row in D57's comparison table | v3: D57's code measures the decision instead |
| 52 | Adversarial debate | D67 | one day covers debate and operations |
| 60 | RAGAS deep-dive | optional in D30 | the library is stalling; `evaluate()` is deprecated |
| 82 | Distillation | a section in D96; routing moves to D85 | used only occasionally in practice |
| 96 | Claude Agent SDK | the OpenAI Agents SDK (D56) | decision to make OpenAI the primary provider |
| — | OpenAI fine-tuning jobs, Evals platform, Assistants, reusable prompts, GPTCache, Gemini SDK section | dropped | retired, closing or frozen (research B) |

## Changes from the stress test (fresher, senior, red-team)

1. **One capstone runtime: LangGraph.** The Agents SDK is taught as the alternative (D56, D65). *(red-team)*
2. **Two days each for R3 and R5.** The days come from three merges: long-running agents into D54/D78, distillation into D96, and containerize + deploy into D82. Each Phase 9 day commits to the R5 repo. *(red-team, senior)*
3. **R3 and R4 rebuilt around the Atlas issue tracker:** an investigator, then a triage pipeline that acts behind approval. Toy builds (weather, send-email, generic support) are replaced with Atlas tools. *(senior)*
4. **Measurement order fixed:** labelled queries and hit@k start at D23; datasets (D43) now come before error analysis (D44); basic tracing moves to D12. *(red-team, fresher)*
5. **Forward references removed:**
   - computer use moves to D72, after sandboxing
   - sub-agent isolation is owned by D64
   - per-user quotas move to D83
   - the Responses output-item model is taught in D8
   - there is one cost tracker, in D12

   *(red-team, fresher)*
6. **Duplicated topics given owners:**
   - critic / evaluator–optimizer → D41
   - caching → D18 and D85
   - background mode → D78
   - migrations → D21, D87 and D88
   - routing → D85
   - SSE → D77
   - `file_search` → D32

   *(senior, red-team)*
7. **Currency fixes and ⚠ verify flags** from research B: tiktoken, effort `none`, model aliases, gpt-transcribe, a DIY prompt registry, RAGAS, `create_agent`, Gradio 6, Python ≥ 3.11, MCP v2, ChatKit's status. *(red-team)*
8. **Learner support:**
   - a first UI with free hosting at D34
   - fast paths and cost estimates on every day
   - primers re-timed and split (A4, A11), with new A12 (metrics), OAuth added to A5, and new A13 (TypeScript)
   - a DSA track for freshers (D63 → D98)
   - no-cost fallbacks: Colab, local staging, file-based audio

   *(fresher, senior)*
9. **New operations day (D88)** on incidents, runbooks and embedding migrations, plus eval-first scoping in D97. *(senior)*

## v3: the lesson-standard pass (2026-11-30)

The day list is unchanged. What changed, per day, is in each entry's **Leaves** line; the review notes are in
`.restructure/ai-v3/` (`SYLLABUS_PASS.md`, `reviews/gemini_triage.md`).

1. **Every lesson is one idea:** a main idea, 3–5 steps around one Orbit example, mostly diagrams, and one
   standalone code block at the end. Exercises, fast paths and depth markers are gone. *(reverses stress-test
   change 8's fast paths)*
2. **Basic tracing moves back to D42;** D12 keeps one JSON log line per call. *(reverses stress-test change 4's
   "basic tracing moves to D12")*
3. **Security touchpoints:** D27 shows the permission filter in code; D28 keeps a one-line warning, and D69
   teaches injection in full. D62's injected-issue demo uses D55's approval gate.
4. **Capstones:** a diagram, one key block, the numbers, and a link to the release folder (`starter/` +
   `solution/`). Phase 9 days no longer commit to a shared R5 repo; R5's folder assembles them.
5. **D02** sets up the project, the key and the Orbit data; the Atlas skeleton is gone and `AGENTS.md` moves
   to D60.
6. **Main-path additions from the review:** a Python MCP client (D39), a Responses vs Chat Completions table
   (D12), a CI workflow shape (D47), real Redis for quotas (D83), a gateway table (D84), routing in D85's
   code, traffic replay as a step (D86), a switching-vs-first-role table (D63), and licences (D91, D96).
7. **Playgrounds on 23 days,** only where interacting beats a diagram.
