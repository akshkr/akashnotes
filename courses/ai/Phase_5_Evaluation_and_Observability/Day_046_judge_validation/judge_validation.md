# Trusting Your Judge

A judge that says pass to everything can still agree with you 7 times in 10. On ten R2 answers, the
`wrong_version` judge from Day 45 agreed with you 8 times in 10, and it still let through two of the three
answers that gave 2.x users 3.x advice.

## The big picture

```mermaid
flowchart TD
    L["You label answers pass or fail, judge hidden"] --> J["The judge labels the same answers"]
    J --> T["2 × 2 table: agreement, TPR, TNR"]
    T --> D{"Good on passes and on fails?"}
    D -->|"no"| R["Read every disagreement"]
    R --> F["Sharpen the rule, add anchors"]
    F -->|"re-measure on held-out labels"| J
    D -->|"yes"| G["It may gate CI"]
```

A judge ([Day 45: LLM-as-Judge](../../Phase_5_Evaluation_and_Observability/Day_045_llm_as_judge/llm_as_judge.md))
is a model's opinion until you measure it against **human labels**: your own pass or fail on the same
answers. Two numbers matter. **TPR** (true positive rate) is the share of your passes the judge also passed.
**TNR** (true negative rate) is the share of your fails the judge also failed: the bad answers it catches.

> **Coming from Software Engineering?** This is testing your tests. A test suite that stays green on broken
> code is worse than none, because it hands you false confidence, and a lenient judge is that suite.

## How it works

### 1. Grade the grader by hand

Take ten R2 answers and label each one yourself, without looking at the judge. Then run the `wrong_version`
judge: "Is every claim true for the Orbit version the question is about?" You failed three answers:

| Case | Question (short) | R2's answer (short) | Judge |
|---|---|---|---|
| issue-1 | On 2.8.0, `--concurrency` is ignored when `ORBIT_CONCURRENCY` is set | Set `concurrency` under `[worker]` in `orbit.toml` | fail |
| issue-41 | `orbit.ini` sets `lease = 900`, yet the job runs twice | Set `lease_seconds = 900` in `orbit.toml` | **pass** |
| issue-43 | `ORBIT_LEASE=5m` makes the worker exit | Use `lease_seconds = 300` in `orbit.toml` | **pass** |

All three give 3.x advice to a 2.x user. On the other seven, you and the judge both said pass.

### 2. Count agreement, TPR and TNR

Put the ten verdicts in a 2 × 2 table. "Pass" is the **positive class**, the outcome the rates are named
after, as in the [eval metrics primer](../../Appendix_Primers/A12_eval_metrics_basics.md).

| | Judge: pass | Judge: fail |
|---|---|---|
| **You: pass** | 7 (TP, true positive) | 0 (FN, false negative) |
| **You: fail** | 2 (FP, false positive) | 1 (TN, true negative) |

- **Agreement** = (TP + TN) / all = 8 / 10 = 0.80.
- **TPR** = TP / (TP + FN) = 7 / 7 = 1.00: it never blocks a good answer.
- **TNR** = TN / (TN + FP) = 1 / 3 = 0.33: it catches one bad answer in three.

A judge that always says pass scores 0.70 agreement, close behind, with a TNR of 0. Agreement rises with the
share of answers that pass, so it hides a lenient judge. Read TPR and TNR together.

### 3. Label 30 cases blind

Ten cases is a first look; teams label about 30 for numbers they act on. Keep two rules. Label **blind**,
with the judge's verdict hidden, or you drift toward agreeing with it. And make sure you have enough fails:

| Fails among your labels | One judge miss moves TNR by |
|---|---|
| 3 | 0.33 |
| 10 | 0.10 |
| 15 | 0.07 |

To get there, draw up to half the cases from the traces that
[Day 44](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md) noted as
`wrong_version`. The notes decide only which cases you label; the labels are fresh.

### 4. Test for position bias

Day 45's pairwise judge picks the better of two answers, 1 or 2. **Position bias** means it favours one
slot, whatever the content. Ask about the same pair twice, swapped:

```mermaid
sequenceDiagram
    participant T as Swap test
    participant J as Pairwise judge
    T->>J: 1 = old prompt's answer, 2 = new prompt's
    J-->>T: "2" (picks the new one)
    T->>J: 1 = new prompt's answer, 2 = old prompt's
    alt it follows the content
        J-->>T: "1" (still the new one)
    else it follows the slot
        J-->>T: "2" (now the old one): position bias
    end
```

Compare the answers it picked, not the slots: a consistent judge changes its number. The fix is to ask
in both orders and count a win only if it survives the swap; otherwise call it a tie.

### 5. Fix the judge and re-measure on held-out labels

Read the disagreements first. Both misses give 2.x away only through `orbit.ini` or `ORBIT_LEASE`. Day 45's
prompt already has that rule, but its examples are for a question that names 2.8 outright. The judge has
never seen a question where only a file or a variable shows the version. So add **anchors**: labelled
example answers in the judge's prompt that show where your line is, of exactly that kind.

```text
anchors  issue-67 and issue-23: neither is among your test labels
q        issue-67: A long batch job runs twice; ORBIT_LEASE is not set.
pass     "2.x leases default to 300 s; set ORBIT_LEASE=900."
fail     "Raise lease_seconds under [worker]."  (a 3.x key; ORBIT_* means 2.x)
q        issue-23: Exponential backoff ignores max_delay_seconds in orbit.ini.
pass     "In 2.x the cap belongs in orbit.ini's [retries] section."
fail     "Move max_delay_seconds to orbit.toml."  (orbit.ini means 2.x)
```

Then run the new judge on your 30 test labels. Say your 30 hold 12 fails: TNR might go from 6 of 12 (0.50)
to 11 of 12 (0.92), with TPR unchanged (illustrative).

> **Watch out:** Never copy a test case into the anchors. The judge has then seen the exam's answers, and
> every number you report is inflated. Each fix is shaped by the same 30, so after two or three rounds,
> label 15–20 fresh cases.

## When to use it

```mermaid
flowchart TD
    A{"About 10 or more human fails?"} -->|"no"| M["Label more fails first"]
    A -->|"yes"| B{"TNR at least 0.8?"}
    B -->|"no: bad answers slip through"| N["Don't gate on it"]
    B -->|"yes"| C{"TPR at least 0.8?"}
    C -->|"no: good answers get blocked"| W["Warn only"]
    C -->|"yes"| G["Let it gate CI"]
```

The 0.8 bar is a common team rule, not a standard; agree on yours. Re-measure whenever the judge's prompt or
model changes.

## The code

```python
# script_id: day_046_judge_validation/agreement
# run: runs · no installs (standard library only)

# Ten R2 answers: your labels first, then the wrong_version judge's (D45).
# "pass" is the positive class.
CASES = ["issue-1", "issue-41", "issue-43", "qa-002", "qa-005",
         "qa-008", "qa-010", "qa-012", "qa-015", "qa-027"]
HUMAN = ["fail", "fail", "fail", "pass", "pass",
         "pass", "pass", "pass", "pass", "pass"]
JUDGE = ["fail", "pass", "pass", "pass", "pass",
         "pass", "pass", "pass", "pass", "pass"]


def agreement(human, judge):
    pairs = list(zip(human, judge))
    tp = pairs.count(("pass", "pass"))
    fn = pairs.count(("pass", "fail"))
    fp = pairs.count(("fail", "pass"))
    tn = pairs.count(("fail", "fail"))
    return {
        "counts": f"TP={tp} FN={fn} FP={fp} TN={tn}",
        "agreement": (tp + tn) / len(pairs),
        "TPR": tp / (tp + fn),  # your passes the judge passed
        "TNR": tn / (tn + fp),  # your fails the judge caught
    }


always_pass = ["pass"] * len(HUMAN)
for name, verdicts in [("judge", JUDGE), ("always-pass", always_pass)]:
    s = agreement(HUMAN, verdicts)
    print(f"{name:<12} {s['counts']}  agreement {s['agreement']:.2f}"
          f"  TPR {s['TPR']:.2f}  TNR {s['TNR']:.2f}")

missed = [c for c, h, j in zip(CASES, HUMAN, JUDGE) if h != j]
print("read these disagreements:", ", ".join(missed))
```

```text
judge        TP=7 FN=0 FP=2 TN=1  agreement 0.80  TPR 1.00  TNR 0.33
always-pass  TP=7 FN=0 FP=3 TN=0  agreement 0.70  TPR 1.00  TNR 0.00
read these disagreements: issue-41, issue-43
```

The judge beats always-pass by only 0.10 on agreement, but by 0.33 on TNR, and the two cases to read come
out by name.

## Quick check

```toy quiz
{"questions": [
  {"q": "An LLM judge agrees with your labels on 92 of 100 answers. You failed 8 of the 100. Is it ready to gate CI?",
   "options": ["Yes: 92% agreement is high", "Not yet: a judge that passes everything would also score 92%, so check how many of the 8 fails it caught", "No: agreement must be 100% before a judge can gate"],
   "answer": 1, "why": "When most answers pass, agreement stays high even for a lenient judge. TNR, the share of your fails the judge also failed, shows whether it catches bad answers."},
  {"q": "Checked against 30 human labels, an LLM judge passes 95% of the answers you passed (TPR 0.95) but fails only half of those you failed (TNR 0.50). What happens if it gates merges?",
   "options": ["Good changes get blocked half the time", "Half the bad answers pass, so the build stays green while quality drops", "Nothing: the two rates cancel out"],
   "answer": 1, "why": "A low TNR means bad answers slip through. A low TPR is the other failure: good answers get blocked."},
  {"q": "To fix a lenient judge, a teammate copies four of the 30 test cases, with their labels, into the judge's prompt as examples. TNR on those 30 jumps. What's wrong?",
   "options": ["Nothing: examples always help", "The judge has seen part of the test, so the new numbers are inflated", "Four examples are too few to change a judge"],
   "answer": 1, "why": "Examples in the prompt (anchors) must come from other data. Measure only on labels the judge never saw while you tuned it."}
]}
```

<details><summary>Go deeper: kappa and how sure 30 labels make you</summary>

**Cohen's kappa** asks how much two raters agree beyond what chance gives. Work it on the ten-case table.
You and the judge agree on 0.80 of cases (call it p_o). You pass 7 in 10 and the judge passes 9 in 10, so
by chance you both say pass 0.7 × 0.9 = 0.63 of the time and both say fail 0.3 × 0.1 = 0.03. That chance
agreement, p_e, is 0.66.

kappa = (p_o − p_e) / (1 − p_e) = (0.80 − 0.66) / 0.34 ≈ 0.41

The always-pass judge agrees on 0.70, and chance alone gives 0.7 × 1.0 = 0.70, so its kappa is 0. Kappa is a
good single number for "do two labellers agree?". For a gate, TPR and TNR say more, because they show which
way the judge errs.

**Ranges, not points.** Any rate from a few labels is uncertain. A 95% Wilson interval gives a fair range
for a share from a small count:

| Judge caught | TNR | 95% range |
|---|---|---|
| 1 of 3 fails | 0.33 | 0.06 to 0.79 |
| 11 of 12 fails | 0.92 | 0.65 to 0.99 |

Even the fixed judge's TNR could be as low as 0.65, under a 0.8 bar. Labelling more fails narrows the range.

</details>

## Next

You can now trust one judge, but running every judge on every pull request costs money and flakes; that's
[Day 47: Evals in CI: Regression Gates at Scale](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md).
