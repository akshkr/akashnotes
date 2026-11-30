# Evaluating RAG Answers

Every quote in Atlas's answer checks out, and the answer is still wrong. Asked for the default `lease_seconds`, it says "600", quoting `lease_seconds = 600` word for word from the Kubernetes guide. The real default is 300: the guide sets 600 for its own example. The configuration reference was in the prompt too, so retrieval did its job.

## The big picture

```mermaid
flowchart TD
    Q["Question"] --> P["Day 28 pipeline: retrieve, answer, check quotes"]
    P -->|"kept sentences and their sources"| G["Grade on separate questions"]
    G --> F["Faithful?"]
    G --> R["Relevant?"]
    G --> C["Context relevant?"]
    G --> K["Correct?"]
    F & R & C & K --> D["The failing question names the stage to fix"]
```

Day 28's quote check proves the quoted words exist. It can't tell whether the sentence that cites them follows from the source. So you grade each answer on separate yes/no questions. The one that fails points at retrieval, the prompt or the model. A **judge** is a model call that answers one of these questions, with a reason.

> **Coming from Software Engineering?** One overall score is like one test named `test_everything`. Separate checks tell you which part broke.

## How it works

### 1. Grade three answers by hand

The question: "What is the default `lease_seconds`, and what happens when a lease expires?" The [Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md) pipeline retrieved three sources: the configuration reference, the leases page and the Kubernetes guide. Here are three answers it could return, each made of sentences that passed the quote check:

| | Kept sentences | What's wrong |
|---|---|---|
| A | `lease_seconds` defaults to 300. When a lease expires, another worker can claim the job and run it. | Nothing |
| B | `lease_seconds` defaults to 600. When a lease expires, another worker can claim the job and run it. | An example's value, called the default |
| C | Every `heartbeat_seconds`, the worker renews the lease of each job it is running. | True, but it doesn't answer |

B quotes the Kubernetes guide correctly. The quote exists; the sentence says more than the quote does.

### 2. Ask four questions

Grade each answer on each question, pass or fail:

| Question | A | B | C |
|---|---|---|---|
| **Faithful:** do the sources back every sentence? | PASS | FAIL | PASS |
| **Relevant:** does it answer what was asked? | PASS | PASS | FAIL |
| **Context relevant:** did the sources hold the facts needed? | PASS | PASS | PASS |
| **Correct:** does it match the answer key? | PASS | FAIL | FAIL |

B and C both fail "correct", for different reasons. One score would hide that; the grid doesn't. A faithfulness fail is the model or the prompt. A relevance fail is often a vague question or a prompt that lets the model drift. A context fail is retrieval, the job of [Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md)'s metrics.

### 3. A binary faithfulness judge

Code can't tell whether a sentence follows from a source, so a model grades it. The judge gets the sources, the kept sentences and one rule. It returns a reason, then pass or fail (the reply here is illustrative):

```text
instructions: PASS only if every sentence in <answer> is stated in,
              or directly implied by, the <source> blocks. A plausible
              sentence they don't state is a FAIL. Reason, then verdict.
input:        <source doc_id="configuration-reference"> … 300 …
              <source doc_id="deployment-kubernetes"> … = 600 …
              <answer> lease_seconds defaults to 600. When a … </answer>
returns:      {"reason": "The sources give 300 as the default; 600
               is one example's setting.", "passed": false}
```

**Binary** means pass or fail, never 1 to 5. You can compare pass rates between runs directly; a 3 out of 5 needs a threshold nobody agrees on. Putting `reason` first makes the model write its evidence before it decides. [Day 45](../../Phase_5_Evaluation_and_Observability/Day_045_llm_as_judge/llm_as_judge.md) builds judges properly, and [Day 46](../../Phase_5_Evaluation_and_Observability/Day_046_judge_validation/judge_validation.md) checks whether to trust one.

> **Watch out:** A faithfulness judge that never sees the sources can only grade whether a sentence sounds right. It can pass B, because "600" sounds like a plausible lease.

### 4. With or without an answer key

```mermaid
flowchart LR
    F["Faithful"] --> N["No answer key needed: runs on live traffic"]
    R["Relevant"] --> N
    C["Context relevant"] --> N
    K["Correct"] --> E["Needs the answer key: eval set only"]
```

A **reference answer** is the answer key a person wrote. Orbit's `eval/qa_gold.jsonl` has 30, in the case format of [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md). Correctness runs only on those; the other three need only the question, the sources and the answer. Libraries such as DeepEval and RAGAS package these same judges; the course builds its own, and doesn't install RAGAS.

## The code

```python
# script_id: day_030_answer_evaluation/faithfulness_judge
# run: needs key · uv add "openai>=3.46,<4" pydantic
import os
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
SOURCES = {  # stand-in: Day 28's pipeline retrieved these for the question
    "configuration-reference": (
        "| Key | Type | Default | Description |\n"
        "| lease_seconds | int | 300 | Visibility timeout. A job that is not "
        "acknowledged or renewed within this time can be handed to another "
        "worker |"),
    "leases-and-heartbeats": (
        "If the deadline passes without an acknowledgement, the broker "
        "assumes the worker is gone and makes the job claimable again. "
        "Another worker runs it. … Every heartbeat_seconds, the worker "
        "supervisor renews the lease of each job it is running."),
    "deployment-kubernetes": (
        "[worker]\nprefetch = 20\nlease_seconds = 600\nheartbeat_seconds = 30"),
}
EXPIRY = "When a lease expires, another worker can claim the job and run it."
ANSWERS = {  # the sentences Day 28's quote check kept
    "A": ["lease_seconds defaults to 300.", EXPIRY],
    "B": ["lease_seconds defaults to 600.", EXPIRY],
    "C": ["Every heartbeat_seconds, the worker renews the lease of each "
          "job it is running."],
}
RULES = ("You check one answer for faithfulness. PASS only if every sentence "
         "in <answer> is stated in, or directly implied by, the <source> "
         "blocks. A plausible sentence they don't state is a FAIL. Give a "
         "one-sentence reason, then the verdict.")

class Verdict(BaseModel):
    reason: str  # first, so the model writes its evidence before deciding
    passed: bool

def judge(sentences: list[str]) -> Verdict:
    sources = "\n".join(f'<source doc_id="{d}">\n{t}\n</source>'
                        for d, t in SOURCES.items())
    answer = " ".join(sentences)
    resp = OpenAI().responses.parse(
        model=MODEL, instructions=RULES, text_format=Verdict,
        input=f"{sources}\n<answer>\n{answer}\n</answer>")
    # output_parsed is None on a refusal: count it as a FAIL
    return resp.output_parsed or Verdict(reason="no verdict", passed=False)

for name, sentences in ANSWERS.items():
    verdict = judge(sentences)
    print(name, "PASS" if verdict.passed else "FAIL", "·", verdict.reason)
```

```text
Output pending: filled from a recorded run.
```

Expect A to pass, B to fail with a reason that names 300, and C to pass. C passing is the point: faithfulness alone can't see that C dodges the question, which is why relevance is a separate judge.

Cost: well under $0.01 on gpt-6-luna, three calls of about 250 tokens in at $0.10 per 1M and a short reply at $0.50 per 1M (illustrative token counts; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A RAG answer says \"lease_seconds defaults to 600\" and quotes \"lease_seconds = 600\" word for word from a deployment example. The quote check passes. What catches the mistake?",
   "options": ["A second quote check with stricter matching", "A faithfulness judge that reads the sentence against its sources", "Higher retrieval recall"],
   "answer": 1, "why": "The quote exists, so string matching passes it. Only a reader of the whole sentence sees that an example's value isn't the default."},
  {"q": "A docs assistant retrieves the right pages. Its answer is true and fully backed by them, but it's about heartbeats when the user asked what happens when a lease expires. Which check fails?",
   "options": ["Faithfulness", "Answer relevance", "Context relevance"],
   "answer": 1, "why": "Faithful answers can still miss the question. Relevance is graded on its own."},
  {"q": "You want to grade a RAG assistant's answers to live user questions, which have no answer key. Which check can't you run?",
   "options": ["Faithfulness", "Answer relevance", "Correctness against a reference answer"],
   "answer": 2, "why": "Correctness compares with an answer key someone wrote, so it runs only on an eval set. The other checks need only the question, sources and answer."}
]}
```

## Next

When the context-relevance check fails, the fix is upstream: [Day 31: Improving Retrieval: Reranking & Contextual Retrieval](../../Phase_3_RAG/Day_031_reranking_contextual_retrieval/reranking_contextual_retrieval.md) gets the right chunk found and ranked first.
