# Evaluating, Shipping & Distilling Small Models

A fine-tune that triages a handful of issues well has proved almost nothing yet. Orbit's 57 eval issues hold
the hard cases on purpose: five non-English issues, all six prompt-injection attempts and an 8,600-word log
dump. At 57 cases, each issue moves the score by under 2 points.

## The big picture

```mermaid
flowchart TD
    G["57 eval issues, never trained on"] -->|"same cases, same prompt"| B["Baseline: gpt-6-luna + strict schema"]
    G -->|"same cases, same prompt"| C["Candidate: the fine-tune + schema"]
    B -->|"scores"| Q{"go_no_go(): rules written first"}
    C -->|"scores"| Q
    Q -->|"GO"| R["Route it, behind a 10% canary"]
    Q -->|"NO-GO, with reasons"| D["Fix the data, race again"]
```

The **baseline** is the system you keep if the new one loses: here `gpt-6-luna` with
[Day 94](../Day_094_should_you_finetune/should_you_finetune.md)'s rubric, examples and strict schema. The
**candidate** is the system on trial, [Day 95](../Day_095_lora_finetuning/lora_finetuning.md)'s LoRA
fine-tune of Qwen3-4B on Day 94's 145 triage examples. A **go/no-go gate** is code that applies release
rules, written before the race, and returns GO or the reasons it blocks. A small model ships only if it wins
that race at a lower cost.

> **Coming from Software Engineering?** It's promoting a new service version: the same regression suite,
> a latency budget and a cost check, with the release criteria agreed before anyone sees the results.

## How it works

### 1. Run a fair race

Two runners compare only on the same track with the same stopwatch. Change anything but the model, and the
result measures that change instead:

| Keep fixed | If it changes |
|---|---|
| The cases: Day 94's 57 eval issues | Cases drawn from the 145 training examples flatter the fine-tune |
| The prompt, byte for byte | The fine-tune learned one prompt; a new one tests the prompt, not the model |
| The scoring: an issue counts only if its type, components and severity are all right | A looser score for one side hides its misses |
| The schema setting: on for both | You measure the schema and the model at once |

Score **slices** too: a slice is a group of cases that share a property, like the five non-English issues
([Day 44](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md)). A model can
win on average and still lose every Spanish and Hindi issue.

### 2. Write the gate before the race

The rules go in the repo, and the commit lands before the first run, so the git history proves nobody moved
the bar to fit the numbers. The rules for Atlas's triage labels:

| Rule | Threshold | Why |
|---|---|---|
| Accuracy may trail the baseline by | 0.02 at most | One case of 57 is 0.018, so one may slip |
| Non-English issues right | no fewer than the baseline | 5 cases; an average would drown them |
| p95 latency | 6 s at most | The route's latency budget |
| Cost per 1,000 issues | below the baseline's | Otherwise there's no reason to switch |

It's [Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)'s regression gate
with latency and cost rules added; in CI, a NO-GO exits 1 the same way. A local model sends no token bill,
but the machine's time still costs money, so count it: seconds per issue ÷ 3,600 × the machine's cost per hour.

A GO doesn't move all traffic. Route triage to the small model, escalating to `gpt-6-luna` when a check
fails ([Day 85](../../Phase_9_Production/Day_085_caching_cost_scale/caching_cost_scale.md)), and ramp it
behind a 10% canary ([Day 87](../../Phase_9_Production/Day_087_shipping_changes_safely/shipping_changes_safely.md)).
The optional R5.1 release does this for the triage labels R1 extracts.

### 3. Try a strict schema before a fine-tune

Two different things go wrong when a small model triages an issue. The output can have the wrong shape (an
invented `comp:worker`, a severity of `high`), or the right shape with wrong values (`bug` for a question,
S3 for an S2). [Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)'s
strict schema fixes the first, and it's often enough:

| | Strict schema | Fine-tune |
|---|---|---|
| Fixes | The shape: every component one of Orbit's 13, severity only S1–S4 | The values: which valid label the model picks |
| Costs | One parameter, no training | Clean data, a GPU run, a new eval, an owner |
| Can't fix | A valid answer with the wrong `type` | A rare invented label, with no schema on |
| Reach for it when | Outputs break your parser | Outputs parse, but the eval says they're wrong |

For a local model, Ollama's `ollama.chat(..., format=<JSON schema>)` gives the same guarantee: it lets the
model emit only tokens that fit the schema. Keep the schema on after a fine-tune; the two fix different
things.

### 4. Distil from a strong teacher

```mermaid
flowchart TD
    U["Unlabelled Orbit issues"] -->|"sent to"| T["Teacher: gpt-6.1-sol"]
    T -->|"its labels"| R["Training rows, leak-checked as in Day 94"]
    R -->|"LoRA, Day 95"| S["Student: Qwen3-4B"]
    S -->|"the same race"| Q{"Gate"}
```

Day 94's 145 examples carry labels that Orbit's maintainers wrote. **Distillation** swaps the labeller:
a small *student* model trains on a strong *teacher* model's answers. Those labels cost API calls instead
of people's time: about $5.00 per 1,000 issues on `gpt-6.1-sol`. That's 1,500 tokens in and about 200 out
per issue, mostly reasoning tokens, which bill as output (illustrative counts; prices as of 2026-11,
[verify](https://developers.openai.com/api/docs/pricing)). The
student copies the teacher's mistakes along with its skill, so the teacher sets its ceiling, and it still
has to pass the same gate.

> **Watch out:** Read the teacher's terms of use before you train on its outputs. Some providers' terms
> forbid using outputs to build a competing model (⚠ verify the current terms of the provider you use).
> Check the student's licence too: Qwen3-4B-Instruct-2507 is Apache-2.0.

## When to use it

Saving about $0.12 per 1,000 issues, as `ft-v2` does below, repays 10 hours of work at $60 an hour only
after about 5 million issues. So cost alone rarely justifies a small model against a cheap API.

| Ship the small model when… | Stay on the API when… |
|---|---|
| Data can't leave your machines (privacy, contracts) | Volume is low, hundreds of calls a day |
| It replaces an expensive model at high volume | The task still changes every week |
| You need it offline or at the edge | Nobody will own retraining and monitoring |

## The code

`go_no_go()` applies the four rules to typed-in race results. The first candidate is Day 95's fine-tune on a
laptop. All five non-English issues are eval issues, so its 145 examples held none. The second adds
teacher-labelled non-English issues and runs on a shared GPU box ([Day 93](../Day_093_vllm_serving/vllm_serving.md)).

```python
# script_id: day_096_evaluating_distilling_small_models/go_no_go
# run: runs · standard library only
N = 57  # Day 94's eval issues, never used in training
LUNA = (0.10, 0.50)  # gpt-6-luna USD per 1M in/out tokens (2026-11; verify)

# The rules, committed before the race (Day 47's gate, plus cost).
MAX_ACC_DROP = 0.02  # one case of 57 is 0.018, so one may slip
MAX_P95_S = 6.0  # the triage route's latency budget


def cloud_usd_per_1k(in_tokens, out_tokens):
    return 1000 * (in_tokens * LUNA[0] + out_tokens * LUNA[1]) / 1e6


def local_usd_per_1k(seconds_per_issue, usd_per_hour):
    """No token bill, but the machine's time still costs money."""
    return 1000 * seconds_per_issue / 3600 * usd_per_hour


def go_no_go(base, cand):
    """Return the reasons to block; an empty list means GO."""
    reasons = []
    drop = (base["right"] - cand["right"]) / N
    if drop > MAX_ACC_DROP:
        reasons.append(f"accuracy fell {drop:.2f} (allowed {MAX_ACC_DROP})")
    if cand["non_english"] < base["non_english"]:
        reasons.append(f"non-English {cand['non_english']}/5, "
                       f"baseline {base['non_english']}/5")
    if cand["p95_s"] > MAX_P95_S:
        reasons.append(f"p95 {cand['p95_s']} s (budget {MAX_P95_S} s)")
    if cand["usd_per_1k"] >= base["usd_per_1k"]:
        reasons.append("cost not below the baseline's")
    return reasons


# stand-in: a run_eval() over the eval issues fills these (illustrative).
# right = issues with type, components and severity all right.
baseline = {"right": 49, "non_english": 4, "p95_s": 2.4,
            "usd_per_1k": cloud_usd_per_1k(1500, 12)}
candidates = {
    "ft-v1, laptop": {"right": 48, "non_english": 2, "p95_s": 6.8,
                      "usd_per_1k": local_usd_per_1k(2.1, 0.50)},
    "ft-v2, GPU box": {"right": 49, "non_english": 4, "p95_s": 0.9,
                       "usd_per_1k": local_usd_per_1k(0.1, 1.20)},
}

for name, run in {"baseline": baseline, **candidates}.items():
    print(f"{name:15} {run['right']}/{N} right,",
          f"${run['usd_per_1k']:.3f} per 1k issues")
for name, cand in candidates.items():
    reasons = go_no_go(baseline, cand)
    print(f"{name}: {'NO-GO' if reasons else 'GO'}")
    for reason in reasons:
        print(f"  - {reason}")
```

```text
baseline        49/57 right, $0.156 per 1k issues
ft-v1, laptop   48/57 right, $0.292 per 1k issues
ft-v2, GPU box  49/57 right, $0.033 per 1k issues
ft-v1, laptop: NO-GO
  - non-English 2/5, baseline 4/5
  - p95 6.8 s (budget 6.0 s)
  - cost not below the baseline's
ft-v2, GPU box: GO
```

`ft-v1` trails by one issue, inside the allowed drop, and still fails three rules an average hides. It loses
two non-English issues, long log-heavy issues push its laptop p95 past budget, and its machine time costs
more than `gpt-6-luna`. `ft-v2` fixes each reason the gate named and passes.

## Quick check

```toy quiz
{"questions": [
  {"q": "A fine-tuned small model scores 1 issue below the cloud baseline on 57 eval issues, inside the allowed drop. It gets 2 of 5 non-English issues right; the baseline gets 4. What should the go/no-go gate say?",
   "options": ["GO: the overall drop is within the threshold", "NO-GO: a small critical slice got worse, and the average hides it", "Rerun until the non-English score improves"],
   "answer": 1, "why": "Five cases barely move a 57-case average, so a model can lose most of a slice and still look fine overall. A per-slice rule catches what the average drowns."},
  {"q": "Your small model's triage labels all come from the allowed list, but the eval shows it often labels questions as bugs. Which fix fits?",
   "options": ["Turn on a strict JSON schema", "Improve the prompt or examples, then fine-tune if that fails", "Raise the temperature"],
   "answer": 1, "why": "A strict schema guarantees the shape, not the values. Wrong values in a valid answer need better instructions, examples or training data."},
  {"q": "An eval report lists a locally served model at $0.000 per 1,000 calls, against $0.156 for a cloud model. What's missing?",
   "options": ["Nothing: local inference has no per-token bill", "The cost of the machine's time, which can make local the dearer option", "The cloud model's cached-input discount"],
   "answer": 1, "why": "No one bills a local model per token, but the hardware still costs money per hour. The machine's cost per hour, divided by the calls it serves in that hour, gives a fair comparison."}
]}
```

<details><summary>Go deeper: is a one-issue gap real?</summary>

Both models answered the same 57 issues, so compare them case by case, not by their two totals. Only the
cases where they disagree carry information. Say the baseline got 3 issues right that the candidate missed,
and the candidate got 2 right that the baseline missed. If both models were equally good, each
disagreement would be a coin toss. Five tosses can't split more evenly than 3 to 2, so this gap is no
evidence of a real difference. That reasoning is McNemar's test.

At 57 cases, an allowed drop of 0.02 is a policy, not a statistical claim. That's fine: you commit to it
before the race. When decisions keep landing close to the line, grow the eval set
([Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md)) instead of
arguing about the threshold.

</details>

## Next

You can now prove whether a model change earns its place, but not yet defend trade-offs like this one under
interview pressure; that's
[Day 97: AI System Design Interviews](../../Phase_11_Career_Launch/Day_097_system_design_interviews/system_design_interviews.md).
