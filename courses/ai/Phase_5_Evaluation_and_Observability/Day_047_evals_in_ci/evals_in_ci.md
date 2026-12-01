# Evals in CI: Regression Gates at Scale

Atlas R2's gate checks each score against a fixed bar, so a drop that stays above the bar ships. A PR that deletes the
prompt's "say I don't know" rule can take abstention from 35 of 35 cases to 33 and still clear R2's 0.85.
Meanwhile every push pays for all 35 cases, about $0.10, and one unlucky case can turn the build red.

## The big picture

```mermaid
flowchart TD
    P["PR push"] --> F["Fast suite: must-pass cases + a sample"]
    K[("Eval cache")] -.->|"replays unchanged calls"| F
    F --> G{"Worse than main?"}
    B[("Baseline: main's last full run")] -.->|"compared with"| G
    G -->|"yes"| X["Block the merge; comment names the cases"]
    G -->|"no"| OK["Mergeable; comment shows the diff"]
    N["Nightly on main: full suite"] -->|"writes"| B
```

A **regression gate** is a required CI check that fails a PR when its eval results are worse than main's.
The **baseline** is main's result for every case, from the last full run. A **flaky case** passes or fails
with no code change. R2's gate from [Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md)
already runs the evals and exits 1 when a score falls below its bar; this gate decides better and costs less.

> **Coming from Software Engineering?** It's a coverage check that fails when coverage drops below main's,
> not below a fixed 80%.

## How it works

### 1. A gate is a smoke alarm

An alarm that rings at toast gets unplugged, and one that sleeps through a fire is worse. So the gate stays
quiet for noise, rings for a real drop, and says which room. It compares with main, allowing a small drop.
It also pins a few **must-pass cases**: ones that guard a rule or a fixed bug, and block on their own.
Here is the hook's PR on all 35 cases (illustrative):

| Check | Main → PR | R2's fixed bar, 0.85 | This gate: main − 0.05 |
|---|---|---|---|
| Abstains when it should | 1.00 → 0.94 (33/35) | passes | **blocks** |
| `unans-4`, Orbit on AWS Lambda (must-pass) | pass → fail | not checked | **blocks** |

### 2. Fast suite on each PR, full suite nightly

The **fast suite** is the 2 must-pass cases plus a sample of 10, so each push gets an answer in minutes. The
**full suite** runs all 35 every night on main, and its results become the baseline. The workflow's shape:

```yaml
on:
  pull_request:          # each PR push: fast suite
  schedule:
    - cron: "17 3 * * *" # nightly, 03:17 UTC: full suite
jobs:
  evals:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: python3 gate.py --event ${{ github.event_name }}
```

`gate.py` picks the full suite when the event is `schedule`. The nightly job saves its results as the
baseline, for example as a workflow artifact, and each PR job downloads the latest one before it compares.
Make `evals` a required status check in branch protection, or the red X is only advice.

> **Watch out:** Write the baseline only from main's nightly run. A PR that rewrites its own baseline always
> passes.

### 3. Rerun failures, quarantine flakes

Say each healthy case fails by chance 5% of the time. If any failure blocks, 1 − 0.95¹² = 46% of 12-case
runs go red for nothing, and the team learns to click Re-run. So rerun only the failures:

```mermaid
flowchart TD
    R["Run the case once"] --> P{"Passed?"}
    P -->|"yes"| OK["Pass, never rerun"]
    P -->|"no"| RR["Rerun, up to 3 attempts"]
    RR --> M{"Which side got 2?"}
    M -->|"fail"| SF["Stable failure: counts against the PR"]
    M -->|"pass"| FL["Flaky: passes, listed in the comment"]
```

Now a healthy case blocks only if it fails twice (about 0.5% of the time), so about 6% of 12-case runs go red,
for about 10% more attempts. In the
hook's PR, `qa-011` failed once, then passed twice. A case that flakes run after run goes on a
**quarantine** list: it still runs and reports, but can't block until someone fixes it. Checks graded by
a [Day 45](../Day_045_llm_as_judge/llm_as_judge.md) judge flake more than code checks, because the judge is a
model too.

### 4. Cache and sample to keep it cheap

The **eval cache** stores each model and judge output under a hash of everything that can change it, so an
unchanged call replays for $0. Leave an input out of the key and the cache replays stale answers:

| In the key | Leave it out, and… |
|---|---|
| Model ID | a model change replays the old model's answers |
| Prompt file's hash ([Day 21](../../Phase_2_Building_with_LLM_APIs/Day_021_prompts_as_code/prompts_as_code.md)) | a prompt edit passes on cached answers |
| Attempt number | every rerun replays the first failure |
| Judge rubric version | judge-graded verdicts go stale |

The hook's PR edits the prompt, so all 12 cases miss and pay. A later push that only fixes a test's typo
replays them for $0. Draw the sample with a fixed seed, so main and the PR are scored on the same cases, and
take both answerable and unanswerable questions.

### 5. Post a diff people read

A red X that says "evals failed" gets rerun; a comment that names the cases gets fixed. The gate keeps one
comment per PR and edits it on each push (cost illustrative):

```text
### Atlas eval gate: BLOCKED
fast suite, 12 cases · prompt rag@v3 vs main's rag@v2
pass rate 0.92 → 0.75 (allowed drop 0.10)
newly failing, must-pass: unans-4 "How do I run Orbit workers on AWS Lambda?"
newly failing: unans-2 "How do I pin Orbit workers to specific GPUs?"
flaky, not blocking: qa-011 (fail, pass, pass)
cost $0.05 · cache 0 hits, 17 misses
```

"Newly failing" is Day 21's flip, posted where the author looks.

## When to use it

| Signal | Blocks? | Why |
|---|---|---|
| A must-pass case fails twice | Yes | It guards a rule or a past bug |
| The pass rate drops more than allowed | Yes | Fast suite 0.10 (one case of 12 is 0.08); full suite 0.05 |
| A flaky case | No, report it | Blocking on coin flips teaches people to ignore the gate |
| A judge not yet checked against human labels ([Day 46](../Day_046_judge_validation/judge_validation.md)) | No, warn | An unchecked grader shouldn't veto a merge |

Promptfoo, a Node tool (Node 22.22 or newer), runs cases from a YAML file and exits with code 100 when any
fails. So it can gate too, but the baseline and must-pass rules stay your code. A model migration takes the same
gate on the full suite: Day 21 runs the drill, and
[Day 87](../../Phase_9_Production/Day_087_shipping_changes_safely/shipping_changes_safely.md) the playbook at
scale.

## The code

```python
# script_id: day_047_evals_in_ci/pass_rate_gate
# run: runs · exits 1
import sys

ALLOWED_DROP = 0.10  # fast suite: one case of 12 is 0.08, so one may slip
MUST_PASS = {"qa-004", "unans-4"}  # always run; a failure blocks

# Main's failures on the same 12 cases, from last night's full suite.
MAIN_FAILED = {"qa-027"}

# This PR's attempts per case (True = passed), typed in.
# stand-in: D20's run_eval() produces these. A failure is rerun,
# up to 3 attempts, until one side has 2.
PR_ATTEMPTS = {
    "qa-001": [True],
    "qa-002": [True],
    "qa-004": [True],
    "qa-006": [True],
    "qa-011": [False, True, True],
    "qa-013": [True],
    "qa-016": [True],
    "qa-021": [True],
    "qa-027": [False, False],
    "unans-1": [True],
    "unans-2": [False, False],
    "unans-4": [False, False],
}


def passed(attempts):
    """The majority of attempts decides."""
    return attempts.count(True) > len(attempts) / 2


def flaky(attempts):
    """Failed at least once, but the majority passed."""
    return passed(attempts) and False in attempts


n = len(PR_ATTEMPTS)
tries = sum(len(a) for a in PR_ATTEMPTS.values())
failed = {case for case, a in PR_ATTEMPTS.items() if not passed(a)}
flakes = [case for case, a in PR_ATTEMPTS.items() if flaky(a)]
main_rate = 1 - len(MAIN_FAILED) / n
pr_rate = 1 - len(failed) / n
drop = main_rate - pr_rate

print(f"fast suite: {n} cases, {tries} attempts")
print(f"pass rate: main {main_rate:.2f} -> PR {pr_rate:.2f}")
print("newly failing:", ", ".join(sorted(failed - MAIN_FAILED)))
print("flaky, not blocking:", ", ".join(flakes))

reasons = [f"must-pass {case} failed" for case in sorted(MUST_PASS & failed)]
if drop > ALLOWED_DROP:
    reasons.append(f"pass rate fell {drop:.2f} (allowed {ALLOWED_DROP:.2f})")
if reasons:
    print("BLOCKED:", "; ".join(reasons))
    sys.exit(1)
print("PASSED")
```

```text
fast suite: 12 cases, 17 attempts
pass rate: main 0.92 -> PR 0.75
newly failing: unans-2, unans-4
flaky, not blocking: qa-011
BLOCKED: must-pass unans-4 failed; pass rate fell 0.17 (allowed 0.10)
```

Either reason alone would block. `qa-011` cost two extra attempts but counted as a pass, and `qa-027` fails on
main too, so it isn't news. Exit code 1 is what makes CI mark the check failed.

## Quick check

```toy quiz
{"questions": [
  {"q": "Your eval gate blocks about half of all PRs, and rerunning the job usually turns it green. What's the best fix?",
   "options": ["Mark the eval job continue-on-error, so it warns instead of blocking", "Rerun only the failing cases and let the majority of up to 3 attempts decide", "Lower the pass-rate bar until it stops failing"],
   "answer": 1, "why": "Most of those failures are noise: healthy cases that fail by chance. Rerunning only failures filters it out for about 10% more calls, while a real failure still fails twice and blocks."},
  {"q": "A PR rewrites the prompt, yet the eval gate passes in under a second and costs $0. What's the likely cause?",
   "options": ["The prompt's hash is missing from the eval cache key, so old answers replay", "The fast suite's sample is too small", "The judge is too lenient"],
   "answer": 0, "why": "A cache key must hold every input that can change the output. Without the prompt's hash, the new prompt is never called; the gate grades the old prompt's cached answers."},
  {"q": "A gate checks each eval score against a fixed bar of 0.85. A PR drops the abstention score from 1.00 to 0.94 and merges. What's the best fix for the gate?",
   "options": ["Raising the bar to 0.99", "Comparing each score with main's last full run, minus a small allowed drop", "Running the whole suite twice"],
   "answer": 1, "why": "A fixed bar can't see a drop that stays above it. Comparing with main catches any real fall, and the allowed drop keeps noise from blocking; a 0.99 bar would block on noise instead."}
]}
```

<details><summary>Go deeper: the full workflow (secrets, caching, the comment)</summary>

The ten-line shape needs a few more things before it can run real evals.

```yaml
permissions:
  contents: read
  pull-requests: write          # to post the comment
concurrency:
  group: evals-${{ github.ref }}
  cancel-in-progress: true      # a new push stops the old, paid run
```

- **Secrets:** add `env: OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}` to the job, a `timeout-minutes`, and
  a separate key with its own spend cap. PRs from forks get no secrets, so run them cache-only and say so.
  Never pair `pull_request_target` (which runs with your secrets) with a checkout of the PR's code.
- **Caching:** restore and save the cache folder with `actions/cache` (⚠ verify its current major version).
  Give each run a unique key, with a shared prefix in `restore-keys`, so every run starts from the latest
  cache and saves what it added.
- **The comment:** `gh pr comment <number> --body-file comment.md --edit-last --create-if-none` keeps one
  comment per PR and edits it on each push. `gh` needs `GH_TOKEN: ${{ github.token }}` in the step's `env`.

</details>

## Next

The gate scores one answer per case, but an agent takes many steps to reach its answer; that's
[Day 48: Your First Agent: The Loop, Stop Conditions & Budgets](../../Phase_6_Agents/Day_048_first_agent/first_agent.md).
