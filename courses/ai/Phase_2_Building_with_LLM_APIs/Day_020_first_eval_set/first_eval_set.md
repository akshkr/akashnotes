# Your First Eval Set

A record can be valid JSON and still be wrong. For issue #63, a record can pass its schema and every
[Day 17](../../Phase_2_Building_with_LLM_APIs/Day_017_semantic_failures/semantic_failures.md) rule with
`components: ["core"]`, while the maintainers' answer is `["broker-redis"]`. No schema or rule can catch that.

## The big picture

```mermaid
flowchart TD
    C["Case: an issue + its answer key"] -->|"the issue"| P["Model: extract a record"]
    P -->|"its output"| K["Checks: compare field by field"]
    C -->|"the answer key"| K
    K -->|"a case passes if every check does"| R["Pass rate over all cases"]
    R -->|"at or above the line"| S["Merge"]
    R -->|"below the line"| B["Block: exit 1"]
```

An **eval set** is an exam with an answer key. Each **case** pairs an input with a trusted answer, and a
**check** is a small function that marks one part of the output right or wrong. The **pass rate** is the
share of cases where every check passed, and it must not drop below a line you pick. Orbit's maintainers
labelled 30 issues by hand for this, in `eval/extraction_gold.jsonl`.

> **Coming from Software Engineering?** An eval set is a test suite that's allowed some failures. Tests
> ([Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md)) must all pass
> because your code is deterministic; an eval gates on a pass rate because the model isn't.

## How it works

### 1. Grade three cases by hand

Take three records an extractor returned (illustrative) and mark two fields against the answer key:
`type` must match exactly, and `components` must hold the same items in any order.

| Issue | `type`: key / output | `components`: key / output | Case passes? |
|---|---|---|---|
| #25 (Spanish, payload too large) | question / question ✓ | core / core ✓ | yes |
| #62 (cron jobs an hour early) | bug / bug ✓ | scheduler / scheduler ✓ | yes |
| #63 (Hindi, Redis in Docker Compose) | question / question ✓ | broker-redis / core ✗ | no |

The pass rate is 2 of 3, or 67%. The `type` field is 3 of 3 and `components` is 2 of 3, so the
per-field view already says where to look.

### 2. Name the parts

| Part | On an exam | In Atlas's eval |
|---|---|---|
| Case | a question and its right answer | issue #63 and its row in the answer key |
| Check | the marking rule | `type` matches exactly; `components` match as a set |
| Pass rate | your score on the exam | 2 of 3 cases pass: 67% |
| Threshold | the pass mark | 80%: below it, the run exits 1 |

The threshold turns a score into a decision. In CI, that exit code blocks the merge;
[Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md) makes the gate robust.

### 3. Write checks as small functions

Each check takes the answer key's value and the output's value and returns pass or fail. Most fields need
one of five kinds:

| Kind | Orbit field | Passes when |
|---|---|---|
| Exact | `type` | `"question"` equals `"question"` |
| Set | `components` | `["flows", "cli"]` equals `["cli", "flows"]` (#109) |
| Contains | `summary` | it names every error code in the key, like `ORB-1001` (#63) |
| Schema | the whole record | it parses as `IssueRecord` ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)) |
| Tolerance | `orbit_version` | `"2.8"` matches `"2.8.0"`, but `"3.0.1"` doesn't match `"3.0.0"` |

Keep each check binary. "Components matched: no" can't be argued with; "0.73 similar" can. Free text like a
summary never matches word for word, so check what it must contain instead. Judging
whether it's *good* takes a model, which is
[Day 45: LLM-as-Judge](../../Phase_5_Evaluation_and_Observability/Day_045_llm_as_judge/llm_as_judge.md).

### 4. Read the failures, not only the score

```mermaid
flowchart TD
    F["#63 FAIL components: want broker-redis, got core"] -->|"why?"| C["The worker fails at startup, so the model picks core"]
    C -->|"what did it miss?"| M["ORB-1001 is a broker error, on a redis:// URL"]
    M -->|"fix the pattern"| R["Prompt rule: a broker error goes to that broker's component"]
    R -->|"rerun every case"| E["New pass rate and failing lines"]
```

The pass rate says whether to worry; the failing lines say what to fix. Don't patch issue by issue: a prompt
with one special case per failure fits the eval's issues and no new ones.
[Day 44](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md) turns this
reading into a method.

> **Watch out:** run the eval twice before you trust its number. A vague issue like #62 can come back as a
> bug on one run and a question on the next, and on five cases one flip moves the pass rate 20 points. Set
> the line at or below the lower of the two scores.

## The code

```python
# script_id: day_020_first_eval_set/run_eval
# run: runs · no installs (Python 3.11+)
import sys

THRESHOLD = 0.80
# Answer key: 5 rows of datasets/orbit/eval/extraction_gold.jsonl, 2 fields
CASES = [
    {"issue_id": 10, "type": "question", "components": ["core"]},
    {"issue_id": 25, "type": "question", "components": ["core"]},
    {"issue_id": 62, "type": "bug", "components": ["scheduler"]},
    {"issue_id": 63, "type": "question", "components": ["broker-redis"]},
    {"issue_id": 74, "type": "feature", "components": ["cli"]},
]
# stand-in: typed-in outputs; Day 17's reliable_extract() makes real ones
OUTPUTS = {
    10: {"type": "question", "components": ["core"]},
    25: {"type": "question", "components": ["core"]},
    62: {"type": "bug", "components": ["scheduler"]},
    63: {"type": "question", "components": ["core"]},
    74: {"type": "feature", "components": ["cli"]},
}


def predict(case):
    # The model call plugs in here: extract a record from the issue's text.
    return OUTPUTS[case["issue_id"]]


def exact(want, got):
    return want == got


def same_set(want, got):  # order doesn't count
    return set(want) == set(got)


CHECKS = {"type": exact, "components": same_set}


def run_eval(cases):
    passed = 0
    for case in cases:
        out = predict(case)
        tag = f"#{case['issue_id']}"
        failed = [f for f, check in CHECKS.items()
                  if not check(case[f], out[f])]
        for f in failed:
            print(f"{tag} FAIL {f}: want {case[f]}, got {out[f]}")
        if not failed:
            print(f"{tag} pass")
            passed += 1
    return passed / len(cases)


rate = run_eval(CASES)
print(f"pass rate: {rate:.0%} (line: {THRESHOLD:.0%})")
if rate < THRESHOLD:
    sys.exit(1)  # a non-zero exit fails the CI job
```

```text
#10 pass
#25 pass
#62 pass
#63 FAIL components: want ['broker-redis'], got ['core']
#74 pass
pass rate: 80% (line: 80%)
```

Four of five cases pass, so the run sits on the line and exits 0. Change #62's `type` in `OUTPUTS` to
`"question"` and run it again: the pass rate drops to 60% and the script exits 1. To grade a real model,
have `predict()` read the issue's text from `issues/issues.jsonl` and pass it to Day 17's
`reliable_extract()`, using Day 16's full `IssueRecord`. Return `result.record.model_dump()`. Five calls
cost well under $0.01 on gpt-6-luna (prices as of 2026-11; verify at the
[pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An extraction eval fails 2 of 20 cases, both on the components field, and both issues name Redis only in their logs. What should you do first?",
   "options": ["Lower the threshold so the run passes", "Add a prompt rule that a broker named in the logs counts as a component, then rerun all 20", "Put those two issues' answers into the prompt"],
   "answer": 1, "why": "The failures share a cause, so fix the cause and rerun everything. Pasting answers in fits these two cases and teaches the model nothing."},
  {"q": "An eval on 5 cases scored 80% on Monday and 60% on Tuesday, with no change to the prompt or code. What's the likely cause?",
   "options": ["The model's output varies between runs, and on 5 cases one flip moves the score 20 points", "The answer key changed overnight", "The pass-rate maths has a bug"],
   "answer": 0, "why": "Model outputs aren't fixed, and small sets magnify each flip. Run twice before you trust a number, and set the line at or below the lower score."},
  {"q": "You want an eval check on a model-written issue summary. Which check is useful?",
   "options": ["The summary equals the answer key's summary word for word", "The summary isn't empty", "The summary names every error code the answer key lists"],
   "answer": 2, "why": "Word-for-word fails correct summaries, and 'not empty' almost never fails. A useful check passes right output and fails wrong output."}
]}
```

<details><summary>Go deeper: how much can five cases tell you?</summary>

A pass rate from a few cases is an estimate, and small sets give wide ranges. The **standard error** is
roughly how far that estimate typically lands from the true rate. For a pass rate p over n cases, it's the
square root of p × (1 − p) / n.

| Cases | Pass rate | One standard error |
|---|---|---|
| 5 | 80% | about 18 points |
| 20 | 70% | about 10 points |

So five cases are a smoke alarm: they catch a change that breaks a field outright, not one that costs
3 points. To compare two prompts, you need more cases
([Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md)) and repeats.
The [A12 primer](../../Appendix_Primers/A12_eval_metrics_basics.md#small-samples-why-20-examples-can-mislead)
works through the numbers.

</details>

## Next

You can now score a prompt, but not yet change one safely; that's
[Day 21: Prompts as Code & Model Migrations](../../Phase_2_Building_with_LLM_APIs/Day_021_prompts_as_code/prompts_as_code.md).
