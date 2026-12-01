# Should You Fine-Tune? Decision & Data

Fine-tuning is the costliest fix for a model that keeps mislabelling Orbit's issues. It pays off only after
cheaper fixes fail on your evals, and only on clean data. Of Orbit's 240 labelled issues, 82 are eval issues
or their duplicates, and training must never see them.

## The big picture

```mermaid
flowchart TD
    M["The model mislabels Orbit issues"] --> L{"Cheaper fixes fail on your evals?"}
    L -->|"no: one of them works"| S["Ship the cheaper fix"]
    L -->|"yes"| D{"Enough clean, leak-free examples?"}
    D -->|"no"| F["Fix the data first"]
    D -->|"yes"| T["Fine-tune an open model (Day 95)"]
```

**Fine-tuning** means training a model further on your own examples, so its weights (the numbers it computes
with) change. A **training example** is one input paired with the answer you want. **Leakage** means eval
items, or near-copies of them, end up in the training data, so the model is graded on answers it has seen.

> **Coming from Software Engineering?** Leakage is testing against the fixtures you developed on: every test
> passes, and the pass proves nothing.

## How to decide

### 1. Climb the ladder

```mermaid
flowchart TD
    P["Triage labels wrong on the eval"] --> R1["Clearer rules and examples (Days 9-10)"]
    R1 -->|"still failing"| R2["Strict schema: labels from a fixed list (Day 16)"]
    R2 -->|"still failing"| G{"Missing facts, or a missing habit?"}
    G -->|"facts"| R3["RAG (Day 28)"]
    G -->|"a habit, or a small model must do it"| R4["Fine-tune"]
    R1 -->|"eval passes"| S["Stop and ship"]
    R2 -->|"eval passes"| S
    R3 -->|"eval passes"| S
```

Each rung is cheaper than the next, so you climb only when the eval score says so
([Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md),
[Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md)). For triage, the
first rung is a severity rubric ([Day 9](../../Phase_2_Building_with_LLM_APIs/Day_009_effective_prompts/effective_prompts.md))
and one worked example per severity, taken from non-eval issues
([Day 10](../../Phase_2_Building_with_LLM_APIs/Day_010_few_shot_prompting/few_shot_prompting.md)). The second
makes each `comp:` label one of Orbit's 13 components, so the model can't invent one
([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)).
[RAG](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md) doesn't fit, because severity is a judgment
call, not a missing fact. Fine-tune only if the eval still falls short and a small or local model must do the
job ([Day 91](../Day_091_open_weight_local/open_weight_local.md)).

That last rung means open weights. OpenAI's self-serve fine-tuning closes to everyone on 2027-01-06, and its
tunable models are the `gpt-4.1` and `gpt-4o` families, not `gpt-6` (as of 2026-11; see the
[deprecations page](https://developers.openai.com/api/docs/deprecations)).

### 2. Know what training can change

| Fine-tuning can change | Fine-tuning can't fix |
|---|---|
| A habit: one output format, one label set | Facts that change ("what's new in 3.2.1?"): that's RAG |
| A judgment learned from many cases, like Orbit's S1–S4 severity | A task you can't evaluate: you won't know if it worked |
| Who does the job: a small model instead of a big one | Bad labels: the model copies them faithfully |

### 3. Build one training example

```json
{"messages": [
  {"role": "system", "content": "Label this Orbit issue: type, components, severity (bugs only)."},
  {"role": "user", "content": "2.8.0: `--concurrency` flag is ignored when ORBIT_CONCURRENCY is set\n\nAfter upgrading..."},
  {"role": "assistant", "content": "type:bug, comp:cli, severity:S3"}
]}
```

This is issue 1 in the **conversational format** that TRL, the Hugging Face library Day 95 trains with,
reads. Each example sits on one line of a JSONL file. The user message is exactly what Atlas sends at triage:
the title and body, no comments. The **target**, the answer the model learns to write, leaves out the `version:` label, which copies the issue form's
version field. Code can set it, and in 94 of Orbit's 227 version labels the title and body never name that
version. Ten Orbit issues hold synthetic emails, phone numbers or keys. Run
[Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)'s `redact()` on every input
before the file leaves your laptop for a cloud GPU.

> **Watch out:** Send the same system prompt at inference as in training. With a different one, the trained
> habit may not fire.

### 4. Count the clean examples, and find the leaks

| Leak | Orbit example | Caught by |
|---|---|---|
| An eval issue itself | Issue 10, a triage gold question | Its id |
| A linked duplicate | Issue 59: eval issues 61 and 62 are marked as its duplicates | Following `duplicate_of` links |
| An unlinked near-copy | Issue 119, "dashboard not loading", and eval issue 177, "dashboard blank" | Shared words |

There's no fixed number of examples that is enough. Train on half the clean set and on all of it, then
score both on the eval issues, racing them the way
[Day 96](../Day_096_evaluating_distilling_small_models/evaluating_distilling_small_models.md) races models. If the score still climbs, more data will help. If it doesn't, check the labels before
you add more.

## The code

```python
# script_id: day_094_should_you_finetune/build_examples
# run: runs · standard library only
import json
import os
import re
from pathlib import Path

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
SYSTEM = "Label this Orbit issue: type, components, severity (bugs only)."
NEAR = 0.25  # share of words two issues have in common

def read(name):
    lines = (DATA_DIR / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]

def words(issue):
    text = (issue["title"] + " " + issue["body"]).lower()
    return set(re.findall(r"[a-z0-9]+", text))

issues = read("issues/issues.jsonl")
held = {r["issue_id"] for r in read("eval/triage_gold.jsonl")}
held |= {r["issue_id"] for r in read("eval/extraction_gold.jsonl")}
parent = {i["id"]: i["duplicate_of"] for i in issues if i["duplicate_of"]}

def root(issue_id):  # follow duplicate_of links to the first report
    while issue_id in parent:
        issue_id = parent[issue_id]
    return issue_id

def is_near(issue, held_words):  # word overlap with any eval issue
    mine = words(issue)
    scores = [len(mine & w) / len(mine | w) for w in held_words]
    return max(scores) >= NEAR

held_roots = {root(h) for h in held}
mates = {i["id"] for i in issues if root(i["id"]) in held_roots} - held
held_words = [words(i) for i in issues if i["id"] in held]
rest = [i for i in issues if i["id"] not in held | mates]
near = {i["id"] for i in rest if is_near(i, held_words)}

train = []
for issue in rest:
    if issue["id"] in near:
        continue
    labels = [x for x in issue["labels"] if not x.startswith("version:")]
    train.append({"id": issue["id"], "messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": issue["title"] + "\n\n" + issue["body"]},
        {"role": "assistant", "content": ", ".join(labels)},
    ]})

leaks = held & {ex["id"] for ex in train}
print(f"labelled issues:     {len(issues)}")
print(f"eval issues:        -{len(held)}")
print(f"their duplicates:   -{len(mates)}")
print(f"near-duplicates:    -{len(near)}  {sorted(near)}")
print(f"training examples:   {len(train)}  (eval issues inside: {len(leaks)})")
print("one target:", train[0]["messages"][2]["content"])
```

```text
labelled issues:     240
eval issues:        -57
their duplicates:   -25
near-duplicates:    -13  [3, 11, 15, 23, 53, 85, 95, 119, 120, 135, 183, 194, 221]
training examples:   145  (eval issues inside: 0)
one target: type:bug, comp:cli, severity:S3
```

The eval set is both gold files, 57 issues. The word check is crude on purpose: it drops 13 issues, and some,
like issue 53, only look like an eval issue. Losing a few good examples costs little, while one leak inflates
every score you report. Embeddings ([Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md)) catch
paraphrases that share few words. To train on the 145, write each example's `messages` as one line of
`data/triage_train.jsonl`, the file [Day 95](../Day_095_lora_finetuning/lora_finetuning.md) loads.

## Quick check

```toy quiz
{"questions": [
  {"q": "A fine-tuned triage model scores 95% on its eval set but much worse on new issues. What's the most likely cause?",
   "options": ["Eval issues, or near-copies of them, were in the training data", "The training file was in JSONL format", "The model was fine-tuned instead of prompted"],
   "answer": 0, "why": "Leakage grades the model on answers it has seen. Drop eval issues, their linked duplicates and near-copies before training."},
  {"q": "An assistant keeps giving outdated answers about a library's newest release. Which fix fits best?",
   "options": ["Fine-tune it on the release notes", "Retrieve the current docs at question time (RAG)", "Add more few-shot examples"],
   "answer": 1, "why": "Fine-tuning changes habits, not facts that keep changing. Retrieval hands the model today's docs on every question."},
  {"q": "Training targets include a version label copied from a form field, and the issue text often doesn't mention the version. What does training on it teach?",
   "options": ["To read versions more carefully", "To guess a version the input doesn't state", "Nothing, because unsupported labels are ignored"],
   "answer": 1, "why": "The model copies its targets. A target the input can't support teaches it to invent; let code set that label instead."}
]}
```

## Next

Today leaves the training run itself:
[Day 95: Hands-On LoRA Fine-Tuning](../Day_095_lora_finetuning/lora_finetuning.md) trains a small model on
examples like these.
