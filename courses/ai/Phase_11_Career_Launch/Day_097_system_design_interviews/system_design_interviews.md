# AI System Design Interviews

An AI design answer that opens with a vector database can't say why it needs one. Orbit's 45 docs pages fit
in one prompt at about 65,000 tokens. So the strong first move is a question: how will we know it works, and
what does a wrong answer cost?

## The big picture

```mermaid
flowchart TD
    S1["1. Clarify (5 min): users, job, constraints"] --> S2["2. Success, eval-first (8 min): metric, eval set, bars"]
    S2 --> S3["3. Simplest baseline (7 min): one diagram, end to end"]
    S3 --> S4["4. Deep-dive (12 min): the 1–2 parts that decide quality"]
    S4 --> S5["5. Production (8 min): cost, latency, failures, safety"]
    S5 --> S6["6. Trade-offs (5 min): what you'd measure and change next"]
    S6 -.->|"the interviewer changes a constraint"| S2
```

Draw no boxes before step 3. Steps 1 and 2 give every later box a reason, and when a constraint changes you
go back to step 2 and the numbers, not the diagram. An **eval-first spec** is the one-page answer to "how will
we know it works?", written before the design. A **back-of-envelope estimate** is a one-minute check that the
design is affordable and fast enough.

> **Coming from Software Engineering?** The eval-first spec is your acceptance tests and SLOs, written
> before the code. What's new: quality is a measured score, and cost scales with tokens, not servers.

## How it works

The prompt below is made up for this lesson, not taken from any company: *"Design an assistant that answers
questions about our open-source job queue's docs."* The library is Orbit.

### 1. Clarify until the goal is testable

Ask what decides the design, and write the answers down. These are the answers a made-up interviewer gives:

| You ask | They answer |
|---|---|
| Who asks, and what do they read? | Users read the 45 public pages; 4 maintainers also see maintainer-only issues |
| What does a wrong answer cost? | A wrong config default breaks a user's deploy; a leaked private issue is worse |
| How much traffic? | About 20,000 questions a day, at most 2 a second at the busiest time |
| May it guess? | No: answer from the docs with sources, or say "I don't know" |
| What already exists? | 30 gold questions with answers, and 40 search queries with their right pages |

The job is now one sentence: answer from the docs with quotes, or abstain. The costly mistake is a leak,
so it becomes a zero-tolerance check.

### 2. Write the eval-first spec

Turn the answers into checks, each with a bar. This is R2's eval set
([Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md)), stated as a spec:

```text
EVAL-FIRST SPEC: Orbit docs assistant
Job:        answer from the docs with quotes, or say "I don't know"
Retrieval:  recall@5 >= 0.80 on 20 held-out queries        (code)
Answers:    faithfulness >= 0.85 on 30 gold questions      (judge)
Abstain:    >= 0.85 right on 30 + 5 unanswerable questions (code)
Never:      0 maintainer-only issues in anonymous searches (code)
Gate:       a PR that scores worse than main, or below a bar, fails
Non-goals:  writing code, questions about other libraries
Risk:       a docs page that carries planted instructions
```

The bars are your proposal, not facts. Saying "I'd start at 0.80 and revisit after the first error analysis"
is the senior move. The methods come from earlier days: a first eval set
([Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md)), gold and production
cases ([Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md)), and the
gate ([Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)).

### 3. Do the numbers out loud

Take R5's ask from [Day 90](../../Phase_9_Production/Day_090_capstone_r5_launch/capstone_r5_launch.md): about
3,500 input and 400 output tokens (illustrative), on `gpt-6-luna` at $0.10 per 1M input and $0.50 per 1M output.

| Number | Arithmetic | Result |
|---|---|---|
| Cost per ask | 3,500 × $0.10/1M + 400 × $0.50/1M | $0.00055 |
| Cost per day | 20,000 × $0.00055 | $11 (about $330 a month) |
| Peak tokens per minute (TPM) | (3,500 + 400) × 2 × 60 | 468,000 TPM |
| Requests in flight at peak | 2 a second × 4 seconds, the latency target | 8 |

Prices are as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing). Peak TPM is set against your
organization's limit, which you read on its limits page, never from memory. The last row is
[Day 93](../../Phase_10_Open_Models_and_Fine_Tuning/Day_093_vllm_serving/vllm_serving.md)'s capacity method:
arrivals a second times seconds per request gives the requests running at once, which sizes your worker and
connection pools. An outage that moves every ask to the fallback, `gpt-6.1-terra`, costs 10× as much: $110 a day.

> **Watch out:** Reasoning tokens bill as output. If the model thinks for 1,500 tokens per ask, output grows
> from 400 to 1,900 tokens and the day costs about $26, not $11.

### 4. Score the answer

After each mock interview, score it on this course's rubric. Each level describes what an answer at that
score does, so two people scoring the same answer tend to agree.

| Dimension | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Scoping | Designs at once | Generic questions | Users, job, constraints | Also non-goals and the cost of a wrong answer |
| Evals | No metric | A metric, no data | Metric, eval set, bars | Also a zero-tolerance check and a gate |
| Design | Wrong shape | Works, but over-built | Simplest design that passes | Also says what would make it grow |
| Production and safety | Not mentioned | "Add guardrails" | Cost and latency numbers, one trust boundary | Also failures, fallbacks and permissions |
| Trade-offs and talk | No options | Lists options | A default and when to switch | Also checks in with the interviewer and keeps time |

A pass is 10 of 15 with no 0, because a 0 is what an interviewer remembers. A **trust boundary** is where text
you don't control, a user's question or a retrieved page, enters the system.

## One example

Framework steps 3 to 6 for the Orbit prompt: Atlas's ask path from R2 to R5, said as an interview answer.

```mermaid
flowchart TD
    Q["Question + the user's group"] --> G["Auth and rate limit (R5)"]
    G --> C{"Cached for this group? (R5)"}
    C -->|"yes: the stored answer"| E
    C -->|"no"| H["Hybrid search, filtered by group (R2)"]
    H --> R["Rerank the top 20, keep 5 (R2)"]
    R --> M["gpt-6-luna writes quoted claims; terra if it's down (R2, R5)"]
    M --> K["Strike claims whose quote isn't in the page; none left: I don't know (R2)"]
    K --> E[("Event log: online evals and alerts (R5)")]
```

| Step | What you say |
|---|---|
| 3. Baseline | "The 65,000 tokens of docs fit in one prompt, and [Day 32](../../Phase_3_RAG/Day_032_long_context_vs_rag/long_context_vs_rag.md) would start there. But maintainers also ask about private issues that change daily, which can't sit in a shared prompt. So: RAG, with the group filter inside the search ([Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md))" |
| 4. Deep-dive | "Keyword search finds exact codes like `ORB-1202` that vectors blur. Each claim must quote its page word for word, or it's struck ([Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md))" |
| 5. Production | "$11 a day and 468,000 peak TPM. Retries and a fallback model ([Day 84](../../Phase_9_Production/Day_084_reliability_fallbacks/reliability_fallbacks.md)). A cache scoped by group, so a maintainer's answer never reaches an anonymous user ([Day 85](../../Phase_9_Production/Day_085_caching_cost_scale/caching_cost_scale.md)). A target of 95% of asks under 4 seconds" |
| 6. Trade-offs | "The reranker stays only if recall@5 rises enough to pay for its latency ([Day 31](../../Phase_3_RAG/Day_031_reranking_contextual_retrieval/reranking_contextual_retrieval.md)). Self-hosting only if the data can't leave our network" |

Then the interviewer changes a constraint: "100× the traffic." Go back to the numbers, not the diagram:
$1,100 a day and 46.8M peak TPM. Cheap fixes come first: cache hits cut both, as on Day 90, and so does a
shorter prompt. New infrastructure comes later.

Self-score: Scoping 3, Evals 3, Design 3, Production and safety 2, Trade-offs 2: 13 of 15, a pass. The 2s show
what to practise next. The spec named planted instructions as a risk, but the answer never said what such a
page could do ([Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md)). And
it never checked in with the interviewer.

## Quick check

```toy quiz
{"questions": [
  {"q": "An interviewer says: design an assistant for our product docs. What should you do first?",
   "options": ["Draw ingest, embed, vector database and model", "Ask who uses it, how success will be measured and what a wrong answer costs", "Choose a chunk size and an embedding model"],
   "answer": 1, "why": "Boxes drawn before the goal is testable have no reason behind them. The clarifying answers and the eval-first spec justify every later choice, such as whether RAG is needed at all."},
  {"q": "An assistant gets 20,000 questions a day. Each uses 3,500 input and 400 output tokens, on a model priced at $0.10 per 1M input and $0.50 per 1M output tokens. About what does a day cost?",
   "options": ["$1.10", "$11", "$110"],
   "answer": 1, "why": "Per question: 3,500 × $0.10/1M + 400 × $0.50/1M = $0.00055. Times 20,000 is $11 a day."},
  {"q": "Midway through your design, the interviewer says: now assume 100× the traffic. What's the strongest next move?",
   "options": ["Redraw the design with more servers and a message queue", "Say the cloud provider scales automatically", "Rerun the numbers: cost per day and peak tokens per minute against the rate limit, then try caching and a shorter prompt"],
   "answer": 2, "why": "In an AI system, tokens drive cost and rate limits, not servers. Going back to the numbers shows what breaks first, and the cheap fixes come before new infrastructure."}
]}
```

<details><summary>Go deeper: a second design, the issue-triage agent</summary>

Another made-up prompt: *"Design an agent that triages our GitHub issues."* The six steps stay the same.
The trap is the word *agent*.

- **Workflow first.** Label, find duplicates and draft a reply is a fixed sequence, so code picks the steps
  ([Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md)). An agent earns its
  place only where the steps can't be known in advance, such as investigating a bug
  ([Day 61](../../Phase_6_Agents/Day_061_capstone_r3_investigator/capstone_r3_investigator.md)). Split into
  several agents only when one measurably fails
  ([Day 64](../../Phase_7_Multi_Agent_Systems/Day_064_multi_agent_when/multi_agent_when.md)).
- **The spec's zero-tolerance check** is an obeyed injection: none of the 6 issues that hide orders
  for an AI may cause a write. The costly miss is an issue that needed a human and didn't get one, so track `needs_human`
  recall on the 30 triaged issues in `triage_gold.jsonl`.
- **Writes wait for approval.** Reading is free; labelling and commenting need a maintainer's click
  ([Day 55](../../Phase_6_Agents/Day_055_human_in_the_loop/human_in_the_loop.md)). A restart must not post the
  same comment twice ([Day 54](../../Phase_6_Agents/Day_054_langgraph_durability/langgraph_durability.md)).
- **Strangers write the input.** Issue text is untrusted. Check the lethal trifecta (private data, untrusted
  text and a way to send data out) for each part ([Day 68](../../Phase_8_Safety_and_Security/Day_068_threat_modeling/threat_modeling.md)).
- **Cost:** triage can wait, so a job queue and Batch or Flex, at half price
  ([Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md)), usually do.

R4 ([Day 76](../../Phase_8_Safety_and_Security/Day_076_capstone_r4_triage/capstone_r4_triage.md)) is the
reference answer. "I built this, and here's the failure I didn't expect" beats any diagram.

</details>

## Next

A design round tests how you think at a whiteboard; a practical round asks you to build a small feature
while someone watches: [Day 98: Practical Interviews: Coding, Take-Homes & DSA](../Day_098_practical_interviews/practical_interviews.md).
