# Prompts as Code & Model Migrations

A prompt edited in place leaves eval numbers nobody can explain. A teammate tweaks Atlas's extraction prompt, and its pass rate on 20 of Orbit's labelled issues falls from 70% to 65% (illustrative). Which wording, and which model, produced each number is now a guess.

## The big picture

```mermaid
flowchart TD
    C["A change: a new prompt or a new model"] --> F["Saved as a new version; the old file stays as it was"]
    F --> E["Same eval cases on old and new"]
    E --> D["Diff the two reports"]
    D --> G{"New version no worse?"}
    G -->|yes| P["Move the active pointer to it"]
    G -->|no| S["Stay on the old one; read the cases that broke"]
```

A **prompt version** is one file you never edit after it ships: `v1.md`, then `v2.md`. An **active pointer** is a small file naming the version production uses. A model change takes the same path, so neither kind of change ships until the [Day 20 eval set](../Day_020_first_eval_set/first_eval_set.md) says it is no worse.

> **Coming from Software Engineering?** A prompt version is a released package: you never edit `1.4.0`, you publish `1.4.1`. A model migration is a major dependency upgrade, gated by the test suite.

## How it works

### 1. Ask "which prompt shipped?"

Day 20's report gives a score but not what produced it. Stamp every report, and every logged call, with the inputs:

```text
before: {"pass_rate": 0.70}
after:  {"pass_rate": 0.70, "prompt": "extract_issue@v1",
         "sha": "0e9a2cf41539", "model": "gpt-6-luna", "effort": "low"}
```

Now "70% from what?" has an exact answer, and spend and failures can be grouped by version.

### 2. Keep each version in its own file

```text
prompts/
├── prompts.lock          # each version's hash, written once
└── extract_issue/
    ├── v1.md             # the rules from Day 16
    ├── v2.md             # v1 plus a severity rubric
    └── active.toml       # version = "v1"
```

The `sha` is a **content hash**: a short fingerprint of the file that changes whenever one character does. A file holding the line `Summarize the issue in 3 bullets.` hashes to `fc22e7a99665`; make it "3 short bullets" and it becomes `3e5ebc93b1c6`. The lock file records each version's hash, so CI fails if anyone edits a published file. Plain files in git work with any provider, and OpenAI's hosted prompt objects shut down on 2026-11-30 ([deprecations](https://developers.openai.com/api/docs/deprecations)).

### 3. Put the model and effort in the version

Each file opens with **front matter**, a small header between `+++` lines, written in TOML (the format of `pyproject.toml`):

```text
+++
model = "gpt-6-luna"
effort = "low"
created = "2026-11-03"
notes = "Adds a severity rubric (S3 vs S2 confusions)."
+++
You extract facts from GitHub issues filed against Orbit, ...
```

The model and its reasoning effort ([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md)) change the output as much as the wording does, so they share the file's hash and its review. Code picks the settings in this order:

```mermaid
flowchart LR
    A{"Model passed in? (a drill)"} -->|yes| U["Use it"]
    A -->|no| B{"Set in the front matter?"}
    B -->|yes| V["Use the file's"]
    B -->|no| W["ATLAS_MODEL, or gpt-6-luna"]
```

A model ID typed anywhere else is one you'll miss on migration day.

### 4. Diff two eval reports

Run v1 and v2 on the same cases and compare them case by case. Here are three of the 20 **dev issues**, the labelled ones you tune the prompt against (illustrative results):

| Issue | Right answer | v1 | v2 | Change |
|---|---|---|---|---|
| #176 export job runs twice | S3 | S2 ✗ | S3 ✓ | fix |
| #157 jobs vanish on managed Redis | S2 | S2 ✓ | S1 ✗ | **flip** |
| #180 `orbit doctor` shows the wrong Python | S4 | S4 ✓ | S4 ✓ | |

The pass rate is 2 of 3 both times, yet v2 behaves differently. A **flip** passed on the old version and fails on the new; a **fix** is the reverse. Write the rule before the run, so nobody argues it after: the pass rate may not fall, and no single field (such as `severity`) may lose more than one case. Then read every flip. Atlas's first release, R1 (Day 22), still runs v1. v2 cleared the gate on the dev issues but failed on the 10 held-out ones (issues you never tuned against).

### 5. Run the migration drill

A **migration drill** is the same gate with the prompt held still and only the model changed. Run it when [Day 7's](../../Phase_1_How_LLMs_Work/Day_007_choosing_a_model/choosing_a_model.md) `shutdown_date` appears on your model, or a cheaper or stronger one ships.

```mermaid
flowchart TD
    T["Trigger: a shutdown date, or a new model"] --> D["Dev issues: v1 on the old model vs v1 on the new"]
    D --> G1{"No worse, at a price you accept?"}
    G1 -->|no| S["Stay"]
    G1 -->|yes| H["Held-out issues, same comparison"]
    H --> G2{"No worse?"}
    G2 -->|no| S
    G2 -->|yes| M["New version: same text, new model; move the pointer"]
    S --> N["Write the entry in MIGRATIONS.md"]
    M --> N
```

Held-out runs only if dev passes, so a bad candidate costs one small run. The candidate's price is part of the decision: `gpt-6.1-terra` costs 10 times `gpt-6-luna` per token (as of 2026-11, [verify](https://developers.openai.com/api/docs/pricing)), so it must earn that. Each drill leaves a dated `MIGRATIONS.md` entry: the decision, the numbers, the rollback.

> **Watch out:** Change the prompt or the model, never both in one run. If the score moves, you can't tell which change moved it.

## The code

```python
# script_id: day_021_prompts_as_code/prompt_diff
# run: needs key · uv add "openai>=3.46,<4"
import hashlib
import os
import tempfile
import tomllib
from pathlib import Path

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
ROOT = Path(tempfile.mkdtemp())  # stand-in: R1 keeps these files in git
HEAD = f'+++\nmodel = "{MODEL}"\neffort = "low"\n+++\n'
ASK = "Give this Orbit bug's severity. Reply with S1, S2, S3 or S4 only.\n"
RUBRIC = ("S1: outage or data loss. S2: a major feature broken for many. "
          "S3: broken, but with a workaround. S4: cosmetic.\n")
(ROOT / "extract_issue").mkdir()
(ROOT / "extract_issue/v1.md").write_text(HEAD + ASK)
(ROOT / "extract_issue/v2.md").write_text(HEAD + ASK + RUBRIC)

def load_prompt(name, version, root=ROOT):  # R1's registry, compact
    text = (root / name / f"{version}.md").read_text()
    _, front, body = text.split("+++\n", 2)
    sha = hashlib.sha256(text.encode()).hexdigest()[:12]
    return {"ref": f"{name}@{version}", "sha": sha, "text": body,
            **tomllib.loads(front)}

CASES = {  # stand-in: 3 Orbit issues, shortened, with the right severity
    176: ("Long nightly export job runs twice: ORB-1101 LeaseExpired. "
          "Both runs succeed, so the export file is written twice.", "S3"),
    157: ("Jobs silently disappear on managed Redis: they never run "
          "and never reach the DLQ. About 300 orders a day get no "
          "receipt.", "S2"),
    180: ("`orbit doctor` prints the system Python version instead of "
          "the virtualenv's. Everything else is right.", "S4")}

def run(prompt, model=None):  # a model passed in beats the file's
    client = OpenAI()
    answers = {}
    for issue_id, (issue, _) in CASES.items():
        resp = client.responses.create(
            model=model or prompt["model"], instructions=prompt["text"],
            input=issue, reasoning={"effort": prompt["effort"]})
        answers[issue_id] = resp.output_text.strip()
    return answers

old = load_prompt("extract_issue", "v1")
new = load_prompt("extract_issue", "v2")
print(f"A = {old['ref']} {old['sha']} · B = {new['ref']} {new['sha']}")
a = run(old)
b = run(new)  # the migration drill: b = run(old, model="gpt-6.1-terra")
CHANGE = {(True, False): "FLIP", (False, True): "fix"}  # (A ok, B ok)
for i, (_, right) in CASES.items():
    change = CHANGE.get((a[i] == right, b[i] == right), "")
    print(f"#{i} want {right}: A {a[i]}  B {b[i]}  {change}")
passed_a = sum(a[i] == right for i, (_, right) in CASES.items())
passed_b = sum(b[i] == right for i, (_, right) in CASES.items())
verdict = "ship B" if passed_b >= passed_a else "stay on A"
print(f"passed: A {passed_a}/3 · B {passed_b}/3 → {verdict}")
```

```text
Output pending: filled from a recorded run.
```

Look for the two hashes on the first line, then any `FLIP`: even when the verdict says ship, open those issues before you move the pointer. For the drill, swap the `b = …` line for its comment and run again.

Cost: well under $0.01 on gpt-6-luna for six short calls (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

The realistic registry, with versions, hashes, `active.toml` and `verify_lock()`, is `atlas/prompts/registry.py` in [the R1 folder](../../releases/r1/).

## Quick check

```toy quiz
{"questions": [
  {"q": "A new prompt version scores the same 70% as the old one on 20 eval cases, but 3 cases flipped from pass to fail and 3 went the other way. What does that tell you?",
   "options": ["Nothing changed, so either version can ship", "The new version behaves differently; read the flipped cases before shipping", "The eval set is broken and needs new cases"],
   "answer": 1, "why": "An average can hide churn. Six cases changed, and the flips are exactly where a new failure shows up."},
  {"q": "A teammate fixes a typo directly in a prompt file that has already shipped, and CI fails: the file no longer matches its recorded hash. What is the right fix?",
   "options": ["Update the hash in the lock file to match", "Publish the fix as a new version and gate it like any change", "Turn off the lock check for typo fixes"],
   "answer": 1, "why": "Old reports cite the old version by name and hash. Editing it in place makes them describe text that no longer exists."},
  {"q": "A team switches the model and rewrites the prompt in the same change. Accuracy drops 10 points. What is the main problem?",
   "options": ["They can't tell which change caused the drop", "The new model needs a longer prompt", "10 points is inside normal noise"],
   "answer": 0, "why": "Change one thing per run: the model or the prompt. Then the diff points at a single cause."}
]}
```

<details><summary>Go deeper: let DSPy choose the few-shot examples</summary>

Hand-tuned examples ([Day 10](../Day_010_few_shot_prompting/few_shot_prompting.md)) are tuned to one model, so after a migration they may no longer be the best ones. **DSPy** is an open-source library that builds the prompt from a spec instead. You declare a *signature* (the inputs, the outputs and a one-line task), wrap it in a module such as `dspy.Predict`, and hand it to an *optimizer*.

`BootstrapFewShot` runs your program on labelled training issues and checks each answer with your metric. It keeps the runs that passed as worked examples, then tops up with plain labelled ones. Cap it with `max_bootstrapped_demos` (4 by default) and `max_labeled_demos` (16 by default, which makes a long prompt). After a model migration you re-run `.compile(student, trainset=...)` instead of re-tuning by hand.

The compiled prompt is still a prompt, so the rules here still apply. Save it as a new version, then gate it against the active one on the same eval cases. DSPy is a heavier dependency, so keep it out of the app's core requirements. (Signatures checked against `dspy==3.4.1`; ⚠ verify how it passes reasoning effort to GPT-6 models.)

</details>

## Next

Today's pieces still run as separate scripts; [Day 22: Capstone R1: The Extractor](../Day_022_capstone_r1_extractor/capstone_r1_extractor.md) puts the schema, the registry and the eval gate into one tested release.
