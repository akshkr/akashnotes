# Career Checkpoint

A resume line that names only tools gives a hiring team nothing to check. Your releases measure real
things: R2 alone scores its search on 20 test queries and runs 20 searches to show anonymous users never
see a maintainer-only issue. Turn R1–R3 into proof an employer can check while the runs are fresh.

## The big picture

```mermaid
flowchart TD
    A["Day 1 audit"] -->|"re-score"| B["Day 63 audit: strengths and gaps"]
    P["A job posting"] -->|"line by line"| M["Requirement map"]
    R["R1–R3 READMEs"] -->|"numbers from your runs"| M
    B --> M
    M -->|"Strong rows"| U["Evidence bullets"]
    M -->|"Gap rows"| G["The later days that close them"]
    U -->|"your track sets the timing"| J["Applications"]
```

Three inputs meet in one table. A **requirement map** puts each line of a job posting next to the file or
README number that proves it. An **evidence bullet** is a resume line built from a Strong row: what you
built, a number, and how you measured it.

> **Coming from Software Engineering?** It's a retro on yourself: rerun the baseline, diff it against Day 1,
> and fix the biggest gaps first. A good bullet reads like a good pull-request description: what changed,
> and how you know it worked.

## How it works

### 1. Re-score the audit

Open `skills_audit.md` from [Day 1](../../Phase_0_Start_Here/Day_001_ai_engineer_role/ai_engineer_role.md),
fill in its D63 column, and leave D1 as it was. Same 20 skills, same 0–5 scale, one rule: score what you can
do without notes. If you'd reread [Day 54](../Day_054_langgraph_durability/langgraph_durability.md) to explain
how a checkpoint resumes a run, that item is a 3, not a 4. Day 1's sample learner, by group:

| Group (items) | D1 | D63 | Max |
|---|---|---|---|
| APIs & prompting (1–3) | 5 | 11 | 15 |
| Structured output (4–5) | 2 | 7 | 10 |
| Retrieval (6–8) | 2 | 10 | 15 |
| Tools & MCP (9–10) | 1 | 6 | 10 |
| Evals & observability (11–13) | 2 | 10 | 15 |
| Agents (14–16) | 3 | 9 | 15 |
| Safety (17–18) | 2 | 3 | 10 |
| Production & ops (19–20) | 7 | 7 | 10 |
| **Total** | **24** | **63** | **100** |

Read a total in three bands: 0–30, early in the material; 31–65, you can build with guidance; 66–100, you
build and debug on your own. 63 sits at the top of the middle band, which is normal here: most new scores are
3s, built once by following the course. The new top 3 gaps, by share of each group's maximum, are Safety
(30%), then Tools & MCP and Agents (60% each).

### 2. Map a posting to what you built

Here is a posting made up for this lesson, not taken from any company: *Applied AI Engineer. Design evals
that drive changes. Build agents that use tools and recover from failure. Trace and cost LLM systems. Deploy and run them in production. Defend against prompt injection.*

| Posting line | Your evidence | Status |
|---|---|---|
| Evals that drive changes | [R2](../../releases/r2/): recall@5 for vector, hybrid and hybrid + rerank; a gate fails the build when a score drops | Strong |
| Agents that recover | [R3](../../releases/r3/): killed mid-write, it resumes without posting twice; a trajectory-eval gate runs in CI | Strong |
| Tracing and cost | R3: a span per graph node and $ per issue, but no trace in your README yet | Partial |
| Deploy and run it | R2's demo share link lasts a week at most | Gap: [Day 77](../../Phase_9_Production/Day_077_fastapi_serving/fastapi_serving.md) on, R5 on [Day 90](../../Phase_9_Production/Day_090_capstone_r5_launch/capstone_r5_launch.md) |
| Injection defence | [R1](../../releases/r1/) reports six injected issues but doesn't defend against them | Gap: [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) |

**Strong** means a release shows it, with a number from your run. **Partial** means you built it but have
no number or proof to point at. **Gap** means it isn't built yet, so name the day that closes it. Map three postings you'd
really apply to. The Gap rows that repeat are your top gaps, and most are later days here: "in progress", not
"missing".

### 3. Turn a Strong row into a bullet

A bullet has four parts: a verb, what you built, a number, and what you measured it on. The number comes
from your README's table, filled from your own recorded run. Until you have one, the bullet has no number.

| Release | The number to quote | Measured on |
|---|---|---|
| R1 | the share of issues with all 6 fields right; $ per 1k issues | the held-out gold issues; the full 240-issue run |
| R2 | recall@5, before and after each retrieval fix; ACL leaks | 20 test queries; 20 anonymous searches |
| R3 | trajectory pass rate; duplicate comments after a crash | 5 hand-labelled issues; one kill and resume |

Say the sample size. With R3's 5 cases, one case moves a rate by 20 points, so write "4 of 5 cases",
not "80%".

> **Watch out:** without a key, R3 runs a scripted model, and its report still names `gpt-6-luna` and a small
> cost. Never put a keyless run's numbers on a resume.

### 4. Decide when to apply

Your track from Day 1 sets the timing. A rough readiness check: three releases with numbers from your runs, a
demo you can show (R2's 20-second recording counts), and one failure per release you can explain.

| Track | Start applying | Resume leads with | Also start now |
|---|---|---|---|
| Switching roles | Now: 3–5 tailored applications a week | Your current job, then R1–R3 | Translate past work: "added retries" → "kept a pipeline reliable under rate limits" |
| First role | Lightly now; in earnest from R4 ([Day 76](../../Phase_8_Safety_and_Security/Day_076_capstone_r4_triage/capstone_r4_triage.md)) | Projects R1–R3, then education | A data-structures-and-algorithms (DSA) habit (below) |

Freshers start DSA practice today: coding rounds are common in first-role interviews, and the skill
builds slowly. [Day 98: Practical Interviews: Coding, Take-Homes & DSA](../../Phase_11_Career_Launch/Day_098_practical_interviews/practical_interviews.md)
shows where it fits in a practical round. Then plan your next 30 days in four weekly lanes: build (fill
README gaps), apply, learn (the days that close your gaps) and, for freshers, DSA.

## One example

Day 1's sample learner, a backend engineer, rewrites their R2 bullet. Values in brackets come from their
recorded run; R2's README keeps them pending until then.

```text
BEFORE  Built a RAG chatbot over a library's docs with Postgres and embeddings.

AFTER   Raised recall@5 from [vector only] to [hybrid + rerank] on 20 test
        queries by adding keyword search and a reranker to a cited docs
        assistant; [0] maintainer-only issues reached anonymous users
        across 20 probe searches.
```

Recall@5 is the share of each query's right pages found in the top 5 results
([Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md)). The after line holds up
because the learner can answer every follow-up:

| An interviewer asks | The answer |
|---|---|
| Measured on what? | The test half (20 of 40) of `retrieval_queries.jsonl`, each query with its gold pages |
| Against what baseline? | The same eval script with vector search only and no reranker |
| What changed? | Keyword (BM25) search fused with vector search, then a cross-encoder reranker |
| What still fails? | A question that names no Orbit version can mix the 2.x and 3.x defaults |

The before line names tools and leaves the interviewer to guess whether any of it worked.

## Quick check

```toy quiz
{"questions": [
  {"q": "On a 0–5 skills audit, you gave yourself a 4 (built it on my own and debugged it) for durable agents. But to explain how a checkpoint resumes a run, you'd need to reread the lesson. What's the honest score?",
   "options": ["4: you did build it", "3: built once by following a guide", "5: you shipped it in a release"],
   "answer": 1, "why": "Score what you can do without notes. Needing the lesson to explain the core mechanism means you followed a guide, which is a 3."},
  {"q": "A resume bullet says an agent passes 100% of its trajectory evals. The eval set has 5 hand-labelled cases. What's the better way to write it?",
   "options": ["Keep 100%: it's true", "Drop the number: small sets don't count", "Write '5 of 5 hand-labelled cases', so the reader sees the sample size"],
   "answer": 2, "why": "With 5 cases, one case moves the rate by 20 points. Stating the count keeps the claim honest and easy to defend in an interview."},
  {"q": "A new graduate has three AI projects with measured numbers but hasn't practised coding-interview problems. What should they start now?",
   "options": ["A daily data-structures-and-algorithms habit, while applying lightly", "Nothing until every project is finished", "Applying to as many jobs as possible with one resume"],
   "answer": 0, "why": "Coding rounds are common in first-role interviews and the skill builds slowly, so practice starts well before the push to apply."}
]}
```

## Next

Your bullets prove one agent works. Phase 7 asks when splitting the work across agents helps, and when it
only adds cost: [Day 64: Multi-Agent Systems: When (Not) to Use Them](../../Phase_7_Multi_Agent_Systems/Day_064_multi_agent_when/multi_agent_when.md).
