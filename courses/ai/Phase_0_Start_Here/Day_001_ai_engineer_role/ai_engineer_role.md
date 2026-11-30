# The AI Engineer: Role, Skills & How to Use This Course

Search a job board for "AI engineer" and one title covers people who train models and people who never
train one. Study for the wrong job and you lose months. Start by knowing which job this course trains,
what you already bring, and where you stand on day one.

## The big picture

```mermaid
flowchart TD
    L["AI lab"] -->|"trains"| F["Foundation model"]
    F -->|"called through an API"| E["You, the AI engineer"]
    E -->|"build, measure, run"| A["Atlas: an assistant for Orbit"]
    A -->|"ships as"| R["5 releases in 100 days"]
```

An AI engineer builds products on top of a model, and someone else builds the model. That model is a
**foundation model**: a large model an AI lab trains on broad data and sells through an API. You decide
what to send it, check what comes back, connect it to data and tools, and run it at a sensible cost. Here
you do that for one product, **Atlas**, an AI assistant for the maintainers of **Orbit**, a made-up
open-source Python library for background jobs.

> **Coming from Software Engineering?** It's backend work with one new kind of dependency: a service that
> can return a different answer to the same request. Testing, reviews, monitoring and on-call all carry over.

## How it works

### 1. Build with models, don't train them

Four jobs hide behind "AI" in a title. The test is one question: does the job *train* models or *build
with* them?

| Role | Main work | What they ship |
|---|---|---|
| Data scientist | Answers questions with data | Analyses, experiments, forecasts |
| ML engineer | Trains and improves models | Trained or fine-tuned models |
| MLOps engineer | Runs the training and serving machines | Pipelines that train and serve models |
| **AI engineer** | **Builds products on foundation models** | **Assistants, extractors, agents** |

Small companies blur these roles. This course builds with models; training appears only in Phase 10.

### 2. A week on the Atlas team

Most of the job is ordinary engineering around one model call. Here is a week as Atlas's AI engineer:

| Day | The problem | Where you learn the fix |
|---|---|---|
| Mon | Atlas's issue extractor tags some issues with a component Orbit doesn't have | [Day 17](../../Phase_2_Building_with_LLM_APIs/Day_017_semantic_failures/semantic_failures.md) |
| Tue | Asked about Orbit 3.x config, Atlas quotes the 2.x page on `orbit.ini` | [Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md) |
| Wed | A teammate's new prompt "looks better" on five examples | [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md) |
| Thu | The bill doubled after whole doc pages went into every request | [Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md) |
| Fri | A coding agent opened a pull request to review | [Day 60](../../Phase_6_Agents/Day_060_coding_agents_skills/coding_agents_skills.md) |

Wednesday is the core habit. You don't trust five outputs; you score both prompts on a fixed set of
hand-checked issues. That check is an **eval**, and you write your first one on Day 20.

### 3. What employers ask for

Course research counted keywords in 320 public AI-engineer postings from nine companies' job boards on
2026-11-06. The sample leans toward AI vendors, and a keyword in a posting says nothing about hours on the
job. Read it as a signal, not a census.

| Skill | Share of postings | Where you learn it |
|---|---|---|
| Evals | 52% | Day 20, then Phase 5 (Days 42–47) |
| Python | 41% | Every day |
| Agents | 36% | Phase 6 (Days 48–63) |

An **agent** is a loop where the model picks the next step, such as calling a tool, until the task is done.
Evals lead the list, so they arrive early, and Phase 5 comes before agents: you can't show an agent got
better without a measurement.

> **Watch out:** Don't collect frameworks. Named ones barely show up: CrewAI and LlamaIndex appeared in none
> of the 320 postings. Learn the patterns, and any team's library is quick to pick up.

### 4. How a lesson works

```mermaid
flowchart TD
    H["Hook: a real problem"] --> B["The big picture: one diagram"]
    B --> S["How it works: 3–5 steps, one example"]
    S -.->|"some days"| T["Try it: a widget"]
    S --> C["The code: one script you run"]
    T -.-> C
    C --> Q["Quick check: a short quiz"]
    Q --> N["Next: what's still unsolved"]
```

Each day is one idea; career days like this one swap the code for a worked example. Atlas ships in five
releases, each a [folder in the repo](../../releases/README.md): `starter/` has a few functions left empty
with failing tests, and `solution/` has them written. Short primers outside the 100 days fill gaps; if
the terminal or Git is new to you, read [A1: Terminal, Git & GitHub](../../Appendix_Primers/A01_terminal_git_github.md) before Day 2.

### 5. Score your starting point

The skills audit lists 20 skills in 8 groups that follow the phases. Score each from 0 to 5, so 100 is the
top total:

| Score | Meaning |
|---|---|
| 0 | Never heard of it |
| 1 | Heard the term; couldn't explain it |
| 2 | Could explain it; haven't built it |
| 3 | Built it once, following a guide |
| 4 | Built it on my own and debugged it |
| 5 | Could teach it, including when not to use it |

Copy the audit in the example below, put your own scores in its D1 column, and save it as
`skills_audit.md`. You score it again on Day 63 and Day 100, so a low score now makes progress visible
later. Score what you can *do*, not what you've read; when unsure, take the lower number. Whether you're
switching roles or seeking a first role changes when you start applying, and [Day 63: Career Checkpoint](../../Phase_6_Agents/Day_063_career_checkpoint/career_checkpoint.md) covers it.

## One example

A backend engineer who has used ChatGPT but never called a model API filled in the D1 column:

```markdown
# Skills audit (Day 1), date: ____
Scores 0-5. Re-score on Day 63 and Day 100.

| # | Group | Skill | D1 | D63 | D100 |
|---|---|---|---|---|---|
| 1 | APIs & prompting | Call an LLM API and read its usage and cost | 2 | | |
| 2 | APIs & prompting | Clear prompts: instructions, examples, format | 2 | | |
| 3 | APIs & prompting | Tokens, context windows and choosing a model | 1 | | |
| 4 | Structured output | Get typed, schema-valid JSON out of a model | 1 | | |
| 5 | Structured output | Valid-but-wrong output: check, re-ask, stop | 1 | | |
| 6 | Retrieval | Embeddings and vector search | 1 | | |
| 7 | Retrieval | Chunking, hybrid search and reranking | 0 | | |
| 8 | Retrieval | A RAG pipeline with citations, and measuring it | 1 | | |
| 9 | Tools & MCP | Function calling and tools a model can use well | 1 | | |
| 10 | Tools & MCP | MCP: use an MCP server and build one | 0 | | |
| 11 | Evals & observability | An eval set that runs on every change | 0 | | |
| 12 | Evals & observability | LLM-as-judge, checked with human labels | 0 | | |
| 13 | Evals & observability | Tracing and error analysis | 2 | | |
| 14 | Agents | An agent loop with stop conditions and budgets | 1 | | |
| 15 | Agents | Durable agents with human approval | 0 | | |
| 16 | Agents | Working safely with coding agents (AGENTS.md, diffs) | 2 | | |
| 17 | Safety | Prompt injection and threat-modelling an AI feature | 1 | | |
| 18 | Safety | Guardrails, safe output handling, personal data | 1 | | |
| 19 | Production & ops | Serve it: API, streaming, job queues, deploy | 4 | | |
| 20 | Production & ops | Run it: reliability, cost, alerts, releases | 3 | | |

Total (max 100): D1 24   D63 ___   D100 ___
Top 3 gaps: 1. Tools & MCP  2. Retrieval  3. Evals & observability
```

The total is 24, normal for day one. The production items (7 of 10) are this engineer's head start; the
three gaps are the groups with the lowest share of their maximum, and they get the closest reading.

## Quick check

```toy quiz
{"questions": [
  {"q": "A job posting says: \"pretrain and fine-tune large models on our GPU cluster.\" Which role is it?",
   "options": ["AI engineer: it mentions models", "ML engineer: the job trains models", "Data scientist: it works with data"],
   "answer": 1, "why": "The test is whether the job trains models or builds products with them. Pretraining and fine-tuning are training, so it's an ML engineer role."},
  {"q": "A teammate says their new prompt looks better on five examples. As the AI engineer, what do you do before shipping it?",
   "options": ["Ship it: five good outputs is enough", "Ask the model whether the new prompt is better", "Score the old and new prompts on the same fixed set of hand-checked examples"],
   "answer": 2, "why": "Model output varies, and a fix for one case can break others. An eval on a fixed set turns 'looks better' into a number you can compare."},
  {"q": "AI-engineer job postings mention evals (scored tests of a model's output) far more often than any named agent framework. What's the best way to study?",
   "options": ["Learn the patterns and how to measure them; pick up a team's framework when you join", "Learn as many frameworks as possible", "Skip evals: they're QA work"],
   "answer": 0, "why": "Frameworks change fast and teams use different ones. Patterns like retrieval, the agent loop and evals carry over to any library."}
]}
```

<details><summary>Go deeper: reading a job posting like a spec</summary>

A posting is a requirements doc written by several people, so read it like a vague ticket.

1. **Find the verbs.** "Build and evaluate", "ship to customers" and "own the reliability of" say more
   than the tool list. "Train", "pretrain" or "research" point to an ML engineer or researcher role.
2. **Map the nouns to phases.** Evals and golden sets: Phase 5. Retrieval and embeddings: Phase 3. Tool
   use and MCP: Phase 4. Agents and orchestration: Phase 6. Latency, cost and SLOs: Phase 9. The two
   phases a posting leans on are where to go deep.
3. **Spot the variant.** An *applied AI engineer* usually builds AI features inside a product team. A
   *forward-deployed engineer* works with a customer's team on their data, so talking and debugging under
   uncertainty matter as much as code.
4. **Read named frameworks as "or equivalent".** A team on LangGraph can hire someone who understands
   durable agent graphs and learns the library on the job. Say so, with a project that shows it.
5. **Note the company type.** AI vendors tend to ask more about evals and their own products; product
   companies, about shipping, cost and user impact.

</details>

## Next

You know the job and your starting score but can't yet call a model; that's
[Day 2: Setup & Your First LLM Call](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md).
