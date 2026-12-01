# LLM-as-Judge

Nobody can reread every answer after every prompt change. R2's eval set has 35 cases, and Day 44's two worst failure modes, `wrong_version` and `half_answer`, both take reading to spot. A regex can't tell that a true 3.x quote is the wrong answer to a 2.x question.

## The big picture

```mermaid
flowchart TD
    A["One R2 answer: the question and its claims"] --> J1["wrong_version judge"]
    A --> J2["half_answer judge"]
    J1 -->|"reason, then yes or no"| V1["Verdict"]
    J2 -->|"reason, then yes or no"| V2["Verdict"]
    V1 --> R["Pass rate per failure mode, on every run"]
    V2 --> R
```

A **judge** is a model call that grades an output on one question ([Day 30](../../Phase_3_RAG/Day_030_answer_evaluation/answer_evaluation.md) built a faithfulness judge). Here each judge owns one failure mode from [Day 44](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md). It returns a **verdict**: a short reason, then yes or no. Counting the yeses over a run gives one pass rate per mode, so you see which mode a change fixed and which it broke.

> **Coming from Software Engineering?** A judge is a lint rule written in English: one rule per bug class, and a message that says why it fired.

## How it works

### 1. Write the judge prompt

A judge prompt has five parts: one yes/no question, the definition that settles edge cases, a passing and a failing example, the evidence to judge, and the reply shape. Here is the `wrong_version` judge, built from Day 44's check:

```text
instructions:  You check one rule. Is every claim true for the Orbit version
               the question is about? 2.x if it names 2.x, orbit.ini or an
               ORBIT_* variable; otherwise 3.x.
               Pass, for a 2.8 question: "Set ORBIT_LEASE=900, in whole seconds."
               Fail: "Raise lease_seconds in orbit.toml."
               Give a one-sentence reason, then the verdict.
input:         Question: Which environment variables does Orbit 2.x read, …
               - <sentence> [<doc_id>, applies to <version>] "<quote>"
returns:       {"reason": "…", "passed": false}
```

The reply is structured output ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)) with `reason` first, so the model writes its evidence before it decides. Each claim carries its page's version label. The label helps but doesn't settle it: `leases-and-heartbeats` applies to all versions and holds rules for each.

### 2. Ask yes or no, not 1 to 5

Take Orbit's gold question `qa-009`, "Which environment variables does Orbit 2.x read, and do they override orbit.ini?". Here are three answers R2 could give. All three start with the same true claim, "Orbit 2.x reads three: ORBIT_BROKER_URL, ORBIT_CONCURRENCY and ORBIT_LEASE", and every quote is word for word from the docs.

| Answer | Second claim | Cites | 1–5 quality (illustrative) |
|---|---|---|---|
| A | Yes, an `ORBIT_*` variable beats `orbit.ini`. | `environment-variables-2x` (2.x) | 5 |
| B | No, Orbit ignores them even if they are set. | `configuration-reference` (3.x) | 3, or 4 on a rerun |
| C | Others, such as `ORBIT_RETRIES`, are ignored without a warning. | `environment-variables-2x` (2.x) | 4 |

B is wrong for a 2.x user, but the score can't say why, and it moves between runs. "Is every claim true for the question's version?" gets a no for B every time, with a reason that names the 3.x page. A pass rate on a yes/no question moves when you fix that mode; an average going from 3.6 to 3.8 doesn't tell you what changed.

### 3. One judge per failure mode

One judge asked "is this answer good?" fails B and C, and you can't tell which fix each needs. Two narrow judges split them:

| Answer | `wrong_version` | `half_answer` |
|---|---|---|
| A | yes | yes |
| B | no: cites a 3.x page | yes: both parts answered |
| C | yes | no: never says whether they beat `orbit.ini` |

These are the verdicts a good judge should give; the code below asks the model for them. Each narrow prompt stays short and carries examples for its own mode. A version filter on search should move only the `wrong_version` rate. And [Day 46](../../Phase_5_Evaluation_and_Observability/Day_046_judge_validation/judge_validation.md) can test each judge against people on its own.

### 4. Pairwise: which version is better?

Sometimes there's no single mode to check: you rewrote the prompt and want to know whether answers got better. A **pairwise** judge sees two answers to the same question and picks one, which is easier than scoring either on its own.

```mermaid
sequenceDiagram
    participant Eval
    participant Judge
    Eval->>Judge: qa-009, Answer 1 (old prompt: C), Answer 2 (new prompt: A)
    Judge-->>Eval: reason "Answer 2 also says variables beat orbit.ini", winner 2
    Note over Eval: count wins, losses and ties over the eval set
```

The reply is the same shape with a different field: a reason, then `winner` as `"1"`, `"2"` or `"tie"`.

> **Watch out:** A pairwise win means "better than the old answer", not "good enough". Two wrong answers still produce a winner, so keep the yes/no judges as the gate.

## When to use it

| You need to know… | Use |
|---|---|
| Does the reply parse, cite a real page, quote it word for word? | Code ([Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md)) |
| Is it the right version? Does it cover the question? | One yes/no judge per mode |
| Are the new prompt's answers better than the old ones? | A pairwise judge |
| Is a wrong verdict costly, like advice on deleting data? | A person, with the judge as a first pass |

Run judges on the cheapest model first (`gpt-6-luna`), and pay for a bigger one only on a mode where the cheap judge proves unreliable.

## The code

```python
# script_id: day_045_llm_as_judge/two_judges
# run: needs key · uv add "openai>=3.46,<4" pydantic
import os
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
client = OpenAI()
QUESTION = ("Which environment variables does Orbit 2.x read, "
            "and do they override orbit.ini?")
VERSION = {"environment-variables-2x": "2.x", "configuration-reference": "3.x"}
ENV_2X = "environment-variables-2x"
THREE = ("Orbit 2.x reads three: ORBIT_BROKER_URL, ORBIT_CONCURRENCY and "
         "ORBIT_LEASE.", ENV_2X, "2.x reads exactly three environment variables")
ANSWERS = {  # stand-in: R2's answers (Day 34), as (sentence, doc, quote)
    "A": [THREE, ("Yes, an ORBIT_* variable beats orbit.ini.", ENV_2X,
                  "In 2.x, an environment variable wins over orbit.ini.")],
    "B": [THREE, ("No, Orbit ignores them even if they are set.",
                  "configuration-reference",
                  "Orbit ignores ORBIT_BROKER_URL, ORBIT_CONCURRENCY and "
                  "ORBIT_LEASE even if they are set")],
    "C": [THREE, ("Others, such as ORBIT_RETRIES, are ignored without a "
                  "warning.", ENV_2X,
                  "Orbit 2.x ignores variables such as ORBIT_RETRIES or "
                  "ORBIT_PREFETCH, and does not warn you about them.")],
}
JUDGES = {  # one per Day 44 failure mode: the question, its rule, examples
    "wrong_version": (
        "Is every claim true for the Orbit version the question is about? "
        "2.x if it names 2.x, orbit.ini or an ORBIT_* variable; otherwise "
        "3.x. Pass, for a 2.8 question: 'Set ORBIT_LEASE=900, in whole "
        "seconds.' Fail: 'Raise lease_seconds in orbit.toml.'"),
    "half_answer": (
        "Does the answer cover every part of the question? Pass: both parts "
        "of a two-part question are answered. Fail: one part never is, "
        "even if every claim is true."),
}

class Verdict(BaseModel):
    reason: str  # first, so the model writes its evidence before deciding
    passed: bool

def judge(rule: str, claims: list[tuple[str, str, str]]) -> Verdict | None:
    lines = [f'- {s} [{d}, applies to {VERSION[d]}] "{q}"'
             for s, d, q in claims]
    resp = client.responses.parse(
        model=MODEL, text_format=Verdict, reasoning={"effort": "low"},
        instructions=("You check one rule. Give a one-sentence reason, "
                      "then the verdict. Rule: " + rule),
        input=f"Question: {QUESTION}\n" + "\n".join(lines))
    return resp.output_parsed  # None on a refusal: no verdict at all

for mode, rule in JUDGES.items():
    for name, claims in ANSWERS.items():
        verdict = judge(rule, claims)
        if verdict is None:
            print(f"{mode:<14} {name}  no verdict")
            continue
        answer = "yes" if verdict.passed else "no "
        print(f"{mode:<14} {name}  {answer}  {verdict.reason}")
```

```text
Output pending: filled from a recorded run.
```

Look for six lines: `wrong_version` says no only for B, and `half_answer` says no only for C, each with a reason naming the 3.x page or the missing `orbit.ini` part. A refusal prints "no verdict" rather than counting as a fail, because it says nothing about the answer.

Cost: well under $0.01 on gpt-6-luna, six calls of about 250 tokens in at $0.10 per 1M and a few hundred out at $0.50 per 1M (illustrative; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A docs assistant's eval uses one judge that scores overall quality from 1 to 5. After a prompt change the average moves from 3.6 to 3.8. What's the main problem with that number?",
   "options": ["It proves the change made answers worse", "It doesn't say which failures got better or worse", "The scale is too narrow; use 1 to 10"],
   "answer": 1, "why": "One yes/no judge per failure mode gives a pass rate per mode, so you can see exactly what a change fixed or broke."},
  {"q": "You rewrote a support bot's prompt and want to know whether its answers improved overall. No single failure mode covers it. Which judge fits?",
   "options": ["A pairwise judge that sees the old and new answer to each question and picks one", "A yes/no judge that asks whether the new answer is good", "A 1-to-5 score for each new answer"],
   "answer": 0, "why": "Picking the better of two answers is an easier, steadier call than scoring either one on its own."},
  {"q": "A pairwise judge prefers the new prompt's answer on 18 of 20 questions. Can you ship the new prompt?",
   "options": ["Yes: it wins 90% of the time", "Not on that alone: winning means better than the old answer, not good enough", "No: pairwise verdicts are never usable"],
   "answer": 1, "why": "Two wrong answers still produce a winner. Keep yes/no judges, one per failure mode, as the gate."}
]}
```

## Next

A judge is a model, so its verdicts can be wrong too; [Day 46: Trusting Your Judge](../../Phase_5_Evaluation_and_Observability/Day_046_judge_validation/judge_validation.md) measures the `wrong_version` judge against human labels.
