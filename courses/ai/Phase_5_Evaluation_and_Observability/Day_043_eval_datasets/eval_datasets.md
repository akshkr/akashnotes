# Building Eval Datasets: Golden, Synthetic & Production

Atlas can pass all 30 `qa_gold` questions and still fail the ones users really ask. Every gold question is a tidy English sentence with an answer in the docs. Orbit's 63 question issues include "jobs stuck", four written in other languages, and nine that never say which version.

## The big picture

```mermaid
flowchart TD
    P["Test plan: who asks × what they want"] --> G["Golden: written by experts"]
    P --> S["Synthetic: one case per grid cell"]
    P --> R["Production: sampled Orbit issues"]
    S -->|"drop ungrounded and duplicate cases"| L["Label: a person reviews each case"]
    G --> L
    R --> L
    L --> V["Versioned dataset: ask v1"]
    V -->|"a pass rate per group of cases"| E["The eval"]
```

An eval can only see what its dataset holds, so the dataset is the eval. A **golden set** is written and checked by people who know the answers, like [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md)'s answer keys and [Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md)'s labelled queries. A **synthetic case** is a question and answer a model wrote from a docs page, for a situation you chose. A **production sample** is a question a real user sent.

> **Coming from Software Engineering?** An eval dataset is a test matrix. You don't test a web app on one browser; you list the axes (browser × OS) and make sure each cell has a test.

## How it works

### 1. Plan the grid

A **dimension** is one way questions differ, such as who asks (the persona) and what they want (the kind). Crossing two dimensions gives cells. Here are six, each filled with a real Orbit issue title:

| Persona | How-to | Troubleshooting |
|---|---|---|
| New user | #191 "how to use flows??" | #10 "worker not picking up jobs" |
| Operator (runs Orbit in production) | #239 "SQS: do I need to set the queue's visibility timeout to match lease_seconds?" | #125 "ORB-1102 WorkerHeartbeatLost during CPU-heavy jobs: is the worker broken?" |
| Upgrader | #68 "Upgrading 2.8.0 to 2.9.0 with jobs still in the queue?" | #101 "upgraded to 3.0 and now nothing works" |

`qa_gold` has no persona field, and all 30 questions read like the docs, so nobody knows which cells it covers. Each value also names a **slice**: all the cases that share it, such as every upgrader question. A slice gets its own pass rate, so a weak cell can't hide in a good average. Version and language are dimensions too; add one only where you expect Atlas to behave differently.

### 2. Generate one case per cell

Give the generator one cell at a time. The cell's values in the prompt are what make the cases differ.

```text
instructions:  You write test questions for a docs assistant.
               Write one question the given person would type,
               in their own words, and its answer from the doc only.
               Copy the supporting sentence as the quote.
input:         Person: upgrader from 2.x to 3.x
               Kind: how-to
               <doc> Leases and heartbeats … </doc>
```

Without the cell, "write five questions about this page" tends to return the page's own wording five times over, like "What is a lease in Orbit?" (illustrative). Variety comes from the cells, not from randomness.

### 3. Filter, dedupe, ground

```mermaid
flowchart TD
    C["Candidate case"] --> Q{"Quote found in the page?"}
    Q -->|"no"| X1["Drop: not grounded"]
    Q -->|"yes"| D{"Close to a kept or golden case?"}
    D -->|"yes"| X2["Drop: duplicate"]
    D -->|"no"| K["Keep as a draft for review"]
```

Say the upgrader cell returns "How often do 2.x workers send heartbeats?" Its quote is on the page, but it's close to qa-029, "How often did Orbit 2.x workers send heartbeats?" The two share 6 of the 9 distinct words between them, over half, so it's dropped: that fact would otherwise count twice. Count every drop: a silent one hides a generator problem. Comparing word sets misses rewordings; [Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md)'s embeddings catch those.

> **Watch out:** The quote check proves the sentence exists, not that the answer follows from it. A person reads every synthetic answer; a wrong one makes the eval reward wrong answers.

### 4. Add production samples from Orbit issues

Synthetic cases fill the cells you thought of; production samples show the ones you didn't. Sample on purpose: a random 10 of the 63 question issues misses all four non-English ones about half the time. That's the chance all 10 come from the other 59: 49%. So take a **stratified sample**, a few from every group:

| Issue | Group | What a right answer does |
|---|---|---|
| #80 "jobs stuck" | vague, no version | names the first checks and asks for version and broker |
| #25 "ORB-1202 PayloadTooLarge al encolar un PDF" | non-English (Spanish) | says to store the PDF and pass a reference |
| #54 "Upgrade?" | no version | asks which version they're on first |

Every one of the 63 has a maintainer reply. Doc ids the reply names in backticks become the expected citations, and the reply becomes a draft answer.

### 5. Label and version

Every case starts as a draft; a maintainer checks its answer against today's docs and marks it reviewed. Replies go stale: #54's reply calls 2.8.0 the latest release, and the docs now say 3.2.1.

```mermaid
flowchart TD
    V1["ask v1: reviewed golden, synthetic and production cases"] -->|"add failures from error analysis (Day 44)"| V11["ask v1.1"]
    V11 -->|"add sampled live traffic (Day 86)"| V2["ask v2"]
    V1 -.->|"hash, counts per slice, parent: none"| M["v1 manifest"]
```

A **manifest** is a small file beside each version: the data's hash, its counts and its parent. Never edit a version in place, since a score on v1 means nothing if v1 changed. Run Atlas on v1 once and keep its pass rate per slice, with the case count beside each: that's the baseline later changes must beat.

## When to use it

| Source | Best for | Blind spot |
|---|---|---|
| Golden | the trusted core, tricky edge cases, questions the docs can't answer | written the way experts write |
| Synthetic | filling empty cells cheaply | the generator's habits; it can't invent needs it hasn't seen |
| Production | what users really ask, in their words | only what users already ask; it holds personal data, so redact first ([Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)) |

## The code

One call per cell of a 2 × 3 grid, with [Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)'s structured output. Each case is checked for its quote, then for overlap with two `qa_gold` questions and the cases kept so far.

```python
# script_id: day_043_eval_datasets/grid_cases
# run: needs key · uv add "openai>=3.46,<4" pydantic
import itertools
import os
import re
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
KINDS = ["how-to", "troubleshooting"]
PERSONAS = ["new user", "operator on call", "upgrader from 2.x to 3.x"]
DOC = (  # stand-in: sentences from the leases-and-heartbeats page, typed in
    "If the deadline passes without an acknowledgement, the broker assumes "
    "the worker is gone and makes the job claimable again. When this "
    "happens Orbit logs ORB-1101 LeaseExpired. A lease expiry also counts "
    "as an attempt under the retry policy. 2.x workers always heartbeated "
    "at one tenth of the lease, which is 30 s with the default.")
GOLDEN = [  # two qa_gold questions this page answers
    "Does a lease expiry count as a failed attempt under the retry policy?",
    "How often did Orbit 2.x workers send heartbeats?",
]
RULES = ("You write test questions for a docs assistant. Write one question "
         "the given person would type, in their own words, and its answer "
         "from the doc only. Copy the supporting sentence as the quote.")

class Case(BaseModel):
    question: str
    expected: str
    quote: str

def grounded(quote: str) -> bool:  # at least 4 words, found in the page
    quote = " ".join(quote.lower().split())
    return len(quote.split()) >= 4 and quote in DOC.lower()

def too_close(a: str, b: str) -> bool:  # share half their words or more
    wa = set(re.findall(r"[a-z0-9_.-]+", a.lower()))
    wb = set(re.findall(r"[a-z0-9_.-]+", b.lower()))
    return len(wa & wb) / max(len(wa | wb), 1) >= 0.5

client = OpenAI()
seen = list(GOLDEN)
for kind, persona in itertools.product(KINDS, PERSONAS):
    resp = client.responses.parse(
        model=MODEL, instructions=RULES, text_format=Case,
        input=f"Person: {persona}\nKind: {kind}\n\n<doc>\n{DOC}\n</doc>")
    case = resp.output_parsed  # None on a refusal or no final text
    if case is None:
        verdict = "no case returned"
    elif not grounded(case.quote):
        verdict = "dropped: quote not in the page"
    elif any(too_close(case.question, q) for q in seen):
        verdict = "dropped: too close to an earlier case"
    else:
        verdict = "kept"
        seen.append(case.question)
    print(f"{kind} · {persona}: {verdict}")
    if case is not None:
        print("    Q:", case.question)
        print("    A:", case.expected)
print(f"kept {len(seen) - len(GOLDEN)} of 6")
```

```text
Output pending: filled from a recorded run.
```

Look for six cells, each with a verdict, and questions that sound like different people. Expect the upgrader cells to come closest to qa-029; if one is kept, read it next to qa-029 and decide whether it's really a new test.

Cost: well under $0.01 on gpt-6-luna, six calls of about 250 tokens in at $0.10 per 1M and a few hundred out at $0.50 per 1M (illustrative token counts; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A docs assistant scores 92% on its eval set, but users say it fails vague questions like \"jobs stuck\". What's the likely cause?",
   "options": ["The model got worse since the last run", "The eval set has no vague questions, so that slice was never tested", "The pass threshold is set too low"],
   "answer": 1, "why": "A score covers only the cases in the set. Plan the dimensions first, then fill every cell, including vague and short questions."},
  {"q": "A generated eval question asks the same thing as a golden-set question, in almost the same words. What should happen to it?",
   "options": ["Drop it, since it would count the same test twice", "Keep it: more cases always help", "Replace the golden question with it"],
   "answer": 0, "why": "A near-copy adds weight to one fact without testing anything new. Dedupe against the golden set as well as the other generated cases."},
  {"q": "A teammate fixes a wrong expected answer directly in a dataset file that past scores were computed on. What's the problem?",
   "options": ["None: the dataset is now more correct", "Old and new scores were measured on different data but carry the same version name", "The file's JSON may stop parsing"],
   "answer": 1, "why": "Write the fix as a new version with its parent recorded, so a score change can be explained. A hash in the manifest catches quiet edits."}
]}
```

## Next

The dataset tells you how often Atlas fails in each slice, not why; [Day 44: Error Analysis: From Traces to Failure Modes](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md) reads the failures and names them.
