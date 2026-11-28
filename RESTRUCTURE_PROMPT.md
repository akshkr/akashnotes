# Prompt: Restructuring Plan for "100 Days: From Software Engineer to AI Engineer"

> Paste everything below the line into a fresh session run from the repo root.
> It produces a **plan only**. No lesson is edited until the plan is signed off.

---

## Mission

You are the **lead curriculum architect** for this 100-day course that turns experienced
software engineers into working AI engineers. Design the restructuring that makes every
day earn its slot: well sequenced, current in 2026, and each day leaves the learner able
to ship something they couldn't before. You produce a **plan**, not the restructure. Every
decision needs a reason, a blast radius, and a way to verify it.

Repo rules, the `script_id` model, lesson anatomy, and the no-renumber rule are in
`CLAUDE.md` (already in your context). Don't restate them. Follow them.

---

## ⚠️ Context budget (read this first; it governs *how* you work)

The lessons total about **1.8 MB (roughly 450k tokens)**, and the prior reports add about
130 KB more. **You (the orchestrator) must never read a lesson file or a large report in
full.** All heavy reading is delegated to subagents, which write compact results to disk.
You work from those digests.

Rules:
1. **Delegate reading.** Only subagents open lesson bodies. Each subagent returns **at most
   5 lines** to you (what it wrote, where, and any blockers). Everything else goes to
   files under `.restructure/`.
2. **Cap every artifact.** Respect the size limits below. If a digest runs over, trim it.
   Don't append more to it.
3. **Verify narrowly.** To check a specific claim, use `grep -n` or `sed -n 'A,Bp'` with
   **≤ 30 lines**. Never `cat` a lesson.
4. **Write, don't hold.** Build the deliverable section by section into
   `.restructure/sections/NN_<name>.md`, then assemble it with `cat`. Don't re-read
   finished sections; they are on disk.
5. **Checkpoint.** After each stage, write `.restructure/STATUS.md` (≤ 15 lines: done,
   next, open questions). If your context is compacted or reset, resume from STATUS.md and
   the digests. Don't redo work.
6. **No dumps.** Don't paste tool output, file listings, or digests back into the chat.

---

## Personas (every decision helps at least one and loses none)

| Persona | Background | Fears | Needs |
|---|---|---|---|
| **Priya**, backend (7 yrs) | Python/Go, APIs, DBs, queues | Drowning in math and papers | Mechanisms as systems, production patterns, a portfolio |
| **Marcus**, full-stack (4 yrs) | TS and some Python, ships product | Toy demos | Streaming UX, tool calling, cost/latency, deployable apps |
| **Dana**, eng lead (12 yrs) | Architecture, reviews, hiring | Not knowing what good looks like | Evals, reliability, security, build-vs-buy, interview language |

**Invariants (never break these):**
1. **It stays a course for software engineers moving into AI.** Every concept is translated
   into something they already know (tokenization ≈ character encoding, RAG ≈ a
   data-access layer, evals ≈ a test suite for non-deterministic code).
2. **The ML-background ceiling stays low.** Intuition first. Math only goes in an optional
   "Under the hood" aside, never on the critical path.

**Voice:** practical, direct, second person, focused on the job change, never academic.
Prefer *move → trim → bridge* over *rewrite*. Keep the signature devices (the
`Coming from Software Engineering?` callout, Mermaid, the Summary mindmap, the Quick
Reference, exercises with collapsible solutions, the What's Next footer). Keep terminology
aligned with `GLOSSARY.md`.

---

## Design principles

1. **Concept before use.** No forward dependencies (known example: the System Prompts day
   uses the SDK before the SDK day).
2. **Every day ships an artifact** (a function, a script, an eval, or an endpoint).
   Reading-only days get merged or repurposed.
3. **Spiral, don't repeat.** A topic can return only if it goes deeper each time.
4. **Capstones are integration tests** (D18, D34, D48, D73, D97). Argue for one evolving
   system or for independent projects, and pick one.
5. **Evals early.** Decide whether a light eval habit should start in Phase 1.
6. **Production is a thread.** Cost, latency, observability, security, and failure handling
   appear where they belong. Phase 7 integrates them.
7. **Current in 2026.** Check coverage of:
   - native structured outputs
   - prompt caching
   - reasoning/adaptive-thinking models
   - tool use and MCP
   - context engineering
   - agent memory
   - retrieval eval and reranking
   - guardrails and PII
   - LLM observability/tracing
   - cost engineering and model routing
   - multimodal inputs
   - evals in CI

   Flag anything dated as modernize, demote, or retire.
8. **Weekly rhythm.** For example, five build days plus one integrate day.

---

## Actions and constraints

Tag every day with exactly one action: **KEEP · MOVE · MODIFY · SPLIT · MERGE · REPURPOSE ·
RETIRE · NEW**.
- The course stays **exactly 100 days** and keeps its **phase identity**. Phase sizes can
  be rebalanced if the evidence supports it.
- Every NEW day is paid for by a MERGE, RETIRE, or REPURPOSE.
- No unverifiable SDK APIs. Say "verify against current docs" for MCP, the Agent SDK,
  RAGAS, and OTel GenAI.
- Model IDs and prices come only from `REFERENCE.md`, and any price carries an "as of /
  verify" caveat.
- Produce **Plan A (no renumber)** and **Plan B (full re-sequence with an old→new map)**.
  Recommend one, and say how much of Plan B's value Plan A captures.

---

## Process (staged, delegated, checkpointed)

### Stage 0: Setup (orchestrator, small reads only)
- Read `REFERENCE.md` and `GLOSSARY.md` (both small).
- Skip `index.md`. The inventory cards replace it.
- `mkdir -p .restructure/{inventory,sections,briefs,personas}` and write STATUS.md.

### Stage 1: Prior decisions digest (1 subagent)
Read `CHANGELOG.md`, `IMPROVEMENT_PLAN.md`, `CURRICULUM_REPORT.md`, `ANALYSIS_REPORT.md`,
and `TRACK6_REPURPOSE_SPECS.md`. Write `.restructure/prior.md` at **≤ 60 lines**:
- decisions already made
- repurposes already done
- known gaps still open
- ideas already rejected, and why

Cite each item as `file:line`.

### Stage 2: Inventory (subagents run in parallel, about 1 per phase; group small phases)
Each subagent reads its lessons in full and writes `.restructure/inventory/phase_N.md` with
**one card per day, ≤ 8 lines per card**, in this exact shape:

```
### D023 `slug` (words: 2400)
- teaches: <≤ 15 words>
- needs: <concept keys> (from D0xx where known)
- provides: <concept keys>
- ships: <artifact or "none">
- stack: <SDKs / models used>
- flags: <≤ 3 issues, each with path:line: forward-dep / redundant-with Dxxx / dated / thin / voice / math-ceiling>
```

Use these **shared concept keys** so the dependency graph lines up across agents (add new
ones with a `+` prefix):
`tokens, attention, sampling, sdk_call, system_prompt, few_shot, cot, structured_output,
pydantic, retry, streaming, testing, embeddings, chunking, vector_db, rag, rerank,
retrieval_eval, tool_call, mcp, agent_loop, planning, memory, context_budget, multi_agent,
eval, llm_judge, guardrails, pii, prompt_injection, prompt_caching, observability,
cost_routing, finetune, quantization, local_models, multimodal, deploy, ci_evals`.

Each subagent replies with ≤ 5 lines. Target size: all 100 cards together **≤ 25k
tokens**.

### Stage 3: Diagnose and design (orchestrator, from the cards only)
- Build the dependency graph from `needs`/`provides`. List every forward edge.
- Find redundancy clusters, 2026 coverage gaps, dated content, and capstone coherence
  problems.
- Spot-check at most about 15 load-bearing claims using the narrow-verify rule. Any claim
  you haven't checked is labelled **hypothesis**.
- Draft the target phase map and the Plan A and Plan B ledgers into `sections/`.

### Stage 4: Stress-test (3 persona subagents in parallel, plus 1 red-team subagent)
Each gets **only** the cards, the ledgers, and the phase map (no lesson files). It writes
`.restructure/personas/<name>.md` in **≤ 40 lines**: where they'd stall, get bored, or get
lost, by day number. The red-team agent writes the strongest case against each major
change. Then you revise the ledgers.

### Stage 5: Change briefs (subagents in parallel, 1 per phase with changes)
For each non-KEEP day in the recommended plan, write `.restructure/briefs/phase_N.md`.
Each brief has:
- objectives (3 bullets)
- an outline (≤ 6 bullets)
- the SWE analogy (1 line)
- the artifact it ships
- salvaged from (`path:line`)

Only **NEW/REPURPOSE** briefs add a **sample paragraph in the course voice, ≤ 90 words**.
These subagents may open the specific source lessons they salvage from.

### Stage 6: Assemble
`cat` the sections and briefs into `RESTRUCTURE_PLAN.md`. Run a final check with `grep -c`
for the 12 section headers and for ledger row counts. Don't re-read the whole document.

---

## Deliverable: `RESTRUCTURE_PLAN.md` (12 sections, in order, with size caps)

1. **Executive summary** (≤ 25 lines): the top 5 changes and the recommended plan.
2. **Diagnosis** (≤ 120 lines): dependency breaks · redundancy · gaps · dated · persona
   friction · capstones. Each item gets one line plus `path:line`.
3. **Target architecture:** a phase map table, plus one Mermaid diagram of the arc and
   capstones.
4. **Concept dependency graph:** one Mermaid graph of concept → introducing day, with no
   forward edges.
5. **Ledgers.**
   - Plan A: 100 rows of `Old # | Title | Action | New title | Rationale (≤ 12 words) | Effort | Risk`.
   - Plan B: 100 rows of `Old # | New # | Action | Note (≤ 10 words)`. Give a full rationale
     only where a row differs from Plan A.
6. **Change briefs:** assembled from `briefs/`.
7. **Capstone redesign** (≤ 40 lines).
8. **Lesson template spec** (≤ 30 lines). Start from the current anatomy and weigh these
   candidates against the cost of maintaining them across 100 files:
   - At a glance (time, prereqs, ships)
   - Why this matters on the job
   - Common pitfalls
   - Interview angle
9. **Migration plan:** batches small enough to review. For each batch list:
   - the files touched
   - the `script_id` rewrites
   - the cross-reference updates
   - the CHANGELOG entry
   - the gate: `check_snippets.py --strict`, a footer sweep, and a "Day N" sweep
10. **Risk register** (a table, ≤ 15 rows).
11. **Owner decisions** (≤ 10 numbered yes/no or A/B questions, each with a recommendation).
12. **Success metrics** (≤ 10 bullets).

---

## Anti-patterns (automatic rejection)

- Reading lessons or large reports in full in the orchestrator context, or pasting digests
  into chat
- Rewriting the voice into textbook prose, or putting ML theory on the critical path
- A NEW day with no paying slot
- A claim with no `path:line` that isn't labelled hypothesis
- Invented model IDs, prices, or SDK signatures
- A plan that can only run as one huge batch
- **Editing any lesson file.** This task produces the plan only.

## Definition of done

- `RESTRUCTURE_PLAN.md` has all 12 sections, and all 100 days have an action in Plans A
  and B.
- Every claim is cited or labelled hypothesis.
- The plan runs batch by batch, with a gate after each batch.
- Owner decisions are short and sharp, and each has a recommendation.
- `.restructure/` holds the digests. Keep it for the execution phase. It is scratch, so
  don't commit it unless the owner asks.
