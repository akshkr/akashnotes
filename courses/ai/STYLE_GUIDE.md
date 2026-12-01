# STYLE_GUIDE: the AI course's rules

Every AI lesson follows the site-wide **[lesson standard](../../docs/LESSON_STANDARD.md)**: the reading
qualities (§2.0), the AI lesson structure and day types (§2.2), voice (§3), math (§4), code (§5), playgrounds
(§6), diagrams (§7) and workflow (§9). Read it first. This file adds what's specific to the AI course; if the
two ever disagree, the standard wins, so fix this file.

Also see `SYLLABUS.md` (each day's type, main idea, steps, end code and **Leaves** line), `REFERENCE.md`
(model IDs, prices, library notes), `docs/facts_pack/` (verified API shapes), `DATASET_SPEC.md` (the Orbit
data) and `day_map.json` (paths, slugs, script_id prefixes).

## 1. Readers and voice

- **Two readers, one path:** working software engineers and freshers with basic Python. Define each term
  in a few words where it first appears; there's no separate fast path. Primers (§8) cover the background.
- **The SWE box** (`> **Coming from Software Engineering?**`) holds one analogy in 1–2 sentences, only when
  it helps. If the analogy target isn't common knowledge (circuit breaker, dependency injection), gloss it in
  a clause, or skip the box.
- **Voice:** second person; a senior colleague at a whiteboard; warm and direct. No hype, vendor slogans or
  textbook tone.
- **Banned filler:** "just", "simply", "obviously", "as you know", "easy", "trivial", "in today's
  fast-paced world", "let's dive in". Write "teams do X because Y", not "as you've seen in prod".
- **Jargon vs readability:** keep the targets (§3 of the standard); a short, defined technical word is
  fine. Keep acronym expansions and parentheses out of long sentences.

## 2. Writing a lesson

**Start from the syllabus entry, not the old lesson.** Its main idea is the lesson; its steps are your
`### 1.`–`### 5.` headings; its "The code" line is the end block; its **Leaves** line is binding (what it
says leaves, leaves). The v2 lesson (in git history and on `main`) is source material: lift its by-hand
example, its best diagrams, its verified facts and its hook. Don't trim it paragraph by paragraph.

**The cut test,** for every paragraph and line of code: *does it help the reader get or use today's one idea?*

| v2 material | Where it goes |
|---|---|
| The "by hand" example | The traced Orbit example in `## How it works` |
| Diagrams | Keep the best; split any that make two points |
| Intuition, analogies | `## The big picture`; one analogy in the SWE box, if it helps |
| "Name the parts" bullets | Bold terms in the big picture, or the step titles |
| Minimal code | `## The code` |
| "Break it" | One step's before/after, a struck table row, or the playground's starting state |
| "Realistic version" (errors, async, types, cost) | The capstone release folders |
| Trade-offs, "In production" | `## When to use it` (or `## How to decide` on decision days); elsewhere, the one Watch out |
| Security touchpoints | The Watch out, plus a link to the owner day (D68–D76) |
| Depth that doesn't fit | The Go deeper block, or cut |
| At a Glance, Pitfalls, "Where we stop", Takeaways, Quick Reference, Exercises, References | Cut |

**Section details** (the order and names are in the standard §2.2; H2 names are fixed, step titles are free):
- **Hook:** 1–3 sentences, the problem, a real Orbit number ("Atlas recommends `heartbeat_interval`, a
  setting Orbit 3.x doesn't have"). Career days may use the learner's own audit or a job posting instead of an
  Orbit number. Lead with the problem: the first sentence becomes the page's subtitle when it's 90 characters
  or fewer. Never "In this lesson…".
- **The big picture:** one diagram of the whole idea, then 2–4 sentences on what to notice. At most about 3
  new terms, in bold, each defined in a few words.
- **How it works:** 3–5 steps, `### 1. Retrieve`, `### 2. Pack the prompt`… Trace one Orbit example through
  the steps (the same question, issue or run) wherever the day's steps allow it, and carry it into the end
  block when you can. Never switch examples inside a step. Each step is 1–3 sentences and one visual (§3); a step that explains
  how pieces connect may run to 4–5 sentences.
- **The Watch out:** at most one per lesson, as `> **Watch out:** …`, one or two sentences, placed where the
  trap appears. Pick the mistake that costs the most.
- **The code:** see §4. After the output: 1–2 sentences reading it, then one cost line when the code calls a
  model: `Cost: about $0.01 on gpt-6-luna (prices as of 2026-11; verify at <REFERENCE link>).`
- **Quick check:** a `toy quiz` with 2–3 questions (format in the standard §6). Prefer judgment ("You see X;
  what's the likely cause?"). One clearly right answer, plausible wrong ones, a `why` that teaches. Each
  question must make sense without the lesson open; it also shows on the site's home page.
- **Go deeper:** optional, one block, at most 300 words:

  ```html
  <details><summary>Go deeper: follow-up questions</summary>

  …markdown…

  </details>
  ```
  Keep the blank lines after `<summary>` and before `</details>`, or the markdown won't render. Nothing
  else in the lesson, or any later day, may depend on it.
- **Next:** `## Next`, then one sentence on what today leaves unsolved, linking the next day by its exact title.

**Day types** change only the middle (standard §2.2). Notes:
- **Decision days** (D07, D32, D38, D41, D57, D64, D94): `## How to decide` holds a decision diagram and a
  table, applied to one Orbit case. The code is the measurement behind the decision, not a tour of options.
- **Capstones:** see §5.
- **Career days** (D01, D63, D97–D100): `## One example` holds a sample answer, README or plan. No code,
  except D98's one kata.
- **Setup** (D02): `## How it works` is the setup checklist; the code is the first call.

**Length:** 400–800 words of prose (prose and tables; code, the quiz, playground settings and diagrams don't
count). Go past 1,200 only when the idea really needs it, and say why in your report; past 2,000 fails. If a
lesson runs long, the idea is too big or a step is explaining what its visual already shows. Never cut a
useful Go deeper block or SWE box just to dodge a number.

**Numbers you can't run yet.** Until a key-needing block's output is recorded, any number the prose needs from
that run (tokens, latency, a score) is illustrative. Say so ("about 700 tokens, illustrative"), keep it
plausible, and never present it as measured.

## 3. Diagrams and short examples

Diagrams are the main way to explain, not decoration.
- **One point each:** about 8 nodes at most, labelled edges, plain words in the boxes. Quote labels that
  contain punctuation: `A["Model (proposes)"]`.
- **A diagram replaces a paragraph:** after it, at most 1–2 sentences on what to notice. If the text repeats
  the diagram, cut the text.
- **Pick the type by the idea:**

| The idea is… | Use |
|---|---|
| a pipeline or a decision | `flowchart` (top-down past 5 nodes, so it fits a phone screen) |
| who sends what to whom (app, model, tool, user) | `sequenceDiagram` |
| something that changes state (a circuit breaker, a job, an agent run) | `stateDiagram-v2` |
| the shape of data (schemas, messages) | a small table, or `classDiagram` |
| timing (retries, streaming, latency) | `gantt` or `timeline`: check it with `--mermaid` and in both site themes before its first use; task labels over about 12 characters need `leftPadding` in the front matter (D81) |

- **How many:** the big picture plus one for each step that has structure, usually 3–5 in a concept lesson.
  No quota: a step that's clearer as a table gets a table.
- **Each step's diagram shows something the big picture doesn't.** If the idea is a loop, draw the loop once
  (the big picture), and let the steps zoom in: one run as a sequence, the exits as states.
- **Short examples:** tables of at most 5 rows; prompt or JSON shapes of at most 10 lines in ```` ```text ````
  or ```` ```json ```` blocks (examples, not code); before/after pairs (a vague prompt and a specific one);
  one-line outputs.
- Every diagram must render: `lesson_check.py <file> --mermaid` runs `mmdc` on each one. Two traps it won't
  catch: in a `sequenceDiagram`, a message label that starts with `#` loses that text on the site, so write
  "issue 171" (or escape it as `#35;171`), not "#171"; and nodes can't hold links, so link the days a diagram
  names in the prose.

## 4. Code

**One block, at the end.** `## The code` holds one runnable block, the last thing before the quiz.
- **Aim for about 40 lines.** Only today's idea: no error handling, async or type ceremony unless that is
  the idea. Readable beats short: no packed one-liners, multi-name assignments or walruses to save lines.
  Past 60 lines, the checker warns and your report says why.
- **Lines of about 80 characters or fewer,** so the block doesn't scroll on a phone.
- **Earlier blocks only when needed,** when a step can't be understood without seeing an API call's shape.
  Prefer a prompt or JSON shape; if it must be Python, keep it to a few lines and mark it `# fragment`.
- **It stands alone.** It runs on copy-paste. Earlier days' work becomes the simplest stand-in that works,
  with a comment naming the day that builds the real one: `# stand-in: D27 builds real hybrid search`. A
  stand-in over about 10 lines means the day holds too many ideas: raise it with the owner, don't grow the code.
- **The first lines:**

  ```python
  # script_id: day_028_rag_pipeline/grounded_answer
  # run: needs key · uv add openai pydantic
  ```
  The id uses the day's `script_id_prefix` from `day_map.json` and a name for what the code does. The `run:`
  class is one of `runs` (no key, no service), `needs key`, `needs service (Postgres)` (name the service),
  `needs GPU`; then what to install. Fragments carry `# fragment` on their second line instead. A `runs` block
  that fails on purpose, like a CI gate that blocks a drop, declares its exit code: `# run: runs · exits 1`.
  `run_scripts.py` then treats exit 1 as the pass.
- **Output:** a ```` ```text ```` block right after the code. Never invent output. A `runs` block (no key, no
  service) shows its real output: run it with `tools/run_scripts.py` and paste what it prints. Every other
  block holds exactly one line until the owner decides how outputs are recorded (Q4):
  `Output pending: filled from a recorded run.`
- **Data:** typed-in Orbit data comes first (5 chunks, 3 issues). When the code reads Orbit files, use
  `DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))`.

**Stack and facts:**
- **Python 3.11+; OpenAI Python SDK 3.x, the Responses API** (`client.responses.create/parse/stream`). Chat
  Completions appears only in D12's comparison table, labelled legacy. Anthropic appears only in D2 and D7.
- **Model IDs** come from `REFERENCE.md`, declared once:
  `MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")`. Never hard-code a retired ID (`gpt-4o`, `gpt-4o-mini`,
  `gpt-4.1`, `o3`, `whisper-1`).
- **Verify, don't guess.** Use only API shapes in `REFERENCE.md` or `docs/facts_pack/`, or ones you confirm by
  introspecting the installed package or reading the official docs or source. If you can't confirm
  something, leave it out, or describe it in prose with "⚠ verify against current docs". Never invent a
  parameter, model ID, price or URL.
- **Secrets and side effects:** read keys from the environment and never print them. Anything that sends,
  deletes or posts waits for approval in examples.
- **Banned** (the checker enforces most of these): module-level `openai.ChatCompletion`;
  `response_format={"type":"json_object"}` (except one labelled comparison); `PyPDF2`; Pydantic v1
  `@validator`; FastAPI `@app.on_event`; `budget_tokens`; date-suffixed Claude IDs; Gradio `type="messages"`;
  `ragas.evaluate()` as the main path; `langgraph.prebuilt.create_react_agent`; low-level MCP `Server`
  boilerplate; GPTCache; OpenAI fine-tuning jobs; the OpenAI Evals platform; the Assistants API.

## 5. Capstones and the release folders

A capstone page (D22, D34, D61, D62, D76, D89, D90) shows the architecture (each part labelled with the day
that built it), `## What this release adds`, one key block, and `## The numbers`: eval score, cost per
request, p95 and known failures.

The full release lives in the repo, one folder per release (`courses/ai/releases/r1/` … `r5/`; see
`releases/README.md`):
- `solution/`: the complete project and its tests, which run offline with fake clients. It's the source of
  truth: edit only this and `release.toml`.
- `starter/`: generated from it by `python3 tools/releases.py starters`, with **2–3 key functions left
  empty** and tests that fail until they're written.
- `README.md`: numbers first (the same numbers as the page), then how to run it, the starter's functions and
  a map of the files.

Each folder stands on its own, so a learner can start at any release or carry on from `solution/`.

**The page's code block is one of the starter's empty functions,** shown solved and marked `# fragment`
(the release's tests run it). Under it, one line tells
the reader how to do the rest: fill in the others in `starter/` and run the tests. Link the folder with a
relative path, `[the R1 folder](../../releases/r1/)`: it works on GitHub, `course_qa.py` checks it, and the
site rewrites links to repo files and folders into GitHub links (`lib/content-links.ts`).

**Names stay the same everywhere,** so stand-ins in lessons match what the releases contain:

| Area | Names |
|---|---|
| Calls, cost | `MODEL`, `complete()`, `count_tokens()`, `cost_from_usage()`, `Budget` / `BudgetExceeded` |
| Records | `Issue`, `IssueRecord`, `DocChunk`; a grounded answer is `Answer(claims)` of `Claim(sentence, doc_id, quote)` (D28, R2); `reliable_extract()` |
| Evals | `run_eval()`, `judge(rule, claims)` (D45: one yes/no judge per failure mode), `agreement()`, the pass-rate gate |
| Retrieval | `load_document()`, `chunk()`, `Index.search()` / `.hybrid_search()`, `rerank()`, `ask()`, `ask_sql()` |
| Tools, MCP | `@tool`, `dispatch()`, `run_one()` / `run_all()` (D37: parallel, with timeouts), `envelope_ok()` / `envelope_err()`, `MockTracker`, the MCP server's `search_docs` (R3) |
| Agents | `run_agent()`, `AgentResult`, `ContextManager`, `MemoryStore`, `make_plan()` / `replan()`, `build_investigator_graph()` |
| Production | `create_app()`, `CircuitBreaker`, `SemanticCache`, `choose_model()`, `evaluate_alerts()`, `canary_gate()`, `go_no_go()` |

Each release's README maps its files to the days that built them.

## 6. Owned topics (teach once; later days link to the owner)

| Topic | Owner |
|---|---|
| Cost tracker | D12 |
| Provider prompt caching | D18 |
| Model-migration drill (small scale) | D21 |
| ACL (permission) filters | D27 |
| Hosted `file_search` | D32 |
| Evaluator–optimizer | D41 |
| Failure-taxonomy method | D44 |
| Idempotent side effects | D54 |
| Sub-agent isolation | D64 |
| `store=False` / retention | D73 |
| SSE over HTTP | D77 |
| Background mode; Redis basics | D78 |
| Tenant isolation | D83 |
| Backoff, circuit breakers | D84 |
| Semantic cache, routing with escalation | D85 |
| Traffic replay, alerts | D86 |
| Migration playbook at scale | D87 |
| Index migration, kill switches | D88 |
| Load-test harness | D90 (reused by D93) |

A day that reuses an owned topic links to the owner in one line and adds only what's new.

## 7. Playgrounds

Only where interacting makes the idea clearer than a diagram (the syllabus names the day's widget in its
Type line). The site can't call a model, so a widget simulates in the browser or replays recorded data.

- **Built:** `flow-stepper` (D08, D35, D48, D55), `grounding` (D28), `tokenizer`, `bpe`, `cost`, `softmax`,
  `embedding`, `search`, `tfidf`, `latency`, `drift`, `capacity`, `quiz` (settings and the day map:
  `docs/PLAYGROUNDS.md` → "The AI course").
- **Planned (✦ in the syllabus):** `context-budget` (D05, D32, D49), `rank-metrics` (D29, D31), `run-compare`
  (D09, needs recorded outputs); and, only if a diagram can't do the job, `chunker`, `schema-check`,
  `judge-agreement`, `attack-defence`, `resilience`.
- A lesson uses only widgets the site has registered. Until the day's widget exists, leave `## Try it` out
  and describe the widget you need in your report.
- **Setting rules:** start in a wrong or naive state the reader fixes (or, for an explore-only widget like
  `tokenizer`, on the surprising case); the widget's fixed words must use the lesson's terms (D48: a "step" is
  a model call, the widget counts "messages"); keep the JSON small; every
  label uses words the lesson has already defined.

## 8. Links and primers

- **Internal links** are relative and stay inside `courses/ai/`:
  `[Day 15: Pydantic for LLM Apps](../../Phase_2_Building_with_LLM_APIs/Day_015_pydantic_for_llms/pydantic_for_llms.md)`
  (paths from `day_map.json`). Link the first reliance on an earlier day, the owner of a reused topic, and
  the next day in `## Next`. Forward pointers are fine ("D69 covers this in full"). **No links to the ML
  course.**
- **External links:** only URLs in `REFERENCE.md` or `docs/facts_pack/`, or ones you fetched and saw return
  200. Official docs first. There's no References section, so link inline where a fact needs it.
- **Primers** (`Appendix_Primers/`, outside the 100 days): link one as `../../Appendix_Primers/<file>.md` where a
  reader may lack the background. They keep their v2 anatomy until step 10 gives them the same qualities.

| File | Topic | Read before |
|---|---|---|
| `A01_terminal_git_github` | Terminal, Git & GitHub | D2 |
| `A02_project_setup_secrets` | Project setup & secrets | D2 |
| `A03_python_for_this_course` | Python for this course | D12 (and D53) |
| `A04a_async_python_basics` | Async Python I | D12 (optional); D22 |
| `A04b_async_python_concurrency` | Async Python II | D22, D37, D77 |
| `A05_http_json_apis` | HTTP, JSON & APIs | D2, D13, D39 |
| `A06_numpy_vectors` | NumPy & vectors | D23 |
| `A07_sql_postgres` | SQL & Postgres | during D23–25 |
| `A08_docker_compose` | Docker & compose | the day before D26 |
| `A09_pytest_and_ci` | pytest & CI | D19 |
| `A10_backend_production_vocabulary` | Backend & production vocabulary | D12 |
| `A11a_model_words` | Model words | D3 |
| `A11b_training_vocabulary` | Training vocabulary | D91 |
| `A12_eval_metrics_basics` | Eval metrics basics | D10 |
| `A13_typescript_for_ai_engineers` | TypeScript for AI engineers (optional) | D79 |

## 9. Definition of done

The standard's §9 gates, with `--course=ai`:
```bash
python3 tools/lesson_check.py <lesson.md> --mermaid
python3 tools/run_scripts.py <lesson.md>        # "needs key/service" is reported apart from failures
python3 tools/readability.py <lesson.md>
python3 tools/course_qa.py --course=ai
python3 tools/releases.py check             # capstones: solutions green, starters red only on their todos
```
Then, beyond the tools:
- The lesson lands its syllabus main idea, follows its **Leaves** line, and uses its day type's sections.
- No forward dependency: everything used comes from an earlier day or is taught here.
- Every ⚠ verify item is resolved, or labelled in the text.
- Names follow §5; owned topics follow §6.
- Open the page in the site, try its playground, and check the browser console for errors.

**What the checker enforces** (`lesson_check.py` treats an AI lesson without `## At a Glance` as v3):
- the sections for the day's type (its `Type:` in `SYLLABUS.md`), in order, with no banned ones;
- 3–5 numbered steps on concept days, and a diagram in the big picture;
- one runnable end block, with its `# run:` line and a `text` output; nothing runnable before it (a
  capstone's block may be a `# fragment` if the section links its release folder);
- a 2–3 question quiz, at most one Go deeper block, and one Watch out;
- no meta phrases ("In this lesson…") and no LaTeX;
- the day exceptions in the standard §2.2.

It warns on everything else here: length, filler words, diagram and table size, shapes over 10 lines, and a
missing cost line. `readability.py` counts the AI course's unavoidable technical words (`TECH_STEMS`) as at
most 2 syllables.
