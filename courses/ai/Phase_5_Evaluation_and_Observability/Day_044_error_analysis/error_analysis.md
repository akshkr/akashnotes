# Error Analysis: From Traces to Failure Modes

Atlas told a user on Orbit 2.8 to edit `orbit.toml`, a file 2.x never reads. The eval marked that answer "correctness: fail", but a failing score can't tell you whether you have one bug or ten.

## The big picture

```mermaid
flowchart TD
    T["Traces from one eval run"] --> N["One note per trace: what broke first"]
    N --> G["Group the notes into failure modes"]
    G --> R["Rank the modes: count × impact"]
    R --> C["A yes/no check for each top mode"]
    C --> F["Fix the top mode, re-run the set"]
    F -->|"read the new traces"| T
```

**Error analysis** means reading real failures, writing down what went wrong, and counting. Each group of similar notes becomes a **failure mode**: one named kind of failure with a one-line definition. The modes and their counts make a **taxonomy**, which tells you what to fix first and what to check on every run after that.

> **Coming from Software Engineering?** This is bug triage: read the logs for the first error, not the last symptom, group the tickets by root cause, and fix the class that costs the most.

## How it works

### 1. Read a trace like a bug report

A trace ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)) records one request from search to answer. Here is one from R2 ([Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md)), on a question taken from Orbit issue #4:

```text
issue-4   On Orbit 2.8, a 7-minute job runs twice. Which setting do I raise?
search    configuration-reference, api-reference-job, …
          all 5 pages are 3.x-only
claim 1   Long jobs run twice when their lease expires.
          [configuration-reference] quote found
claim 2   Raise lease_seconds in the [worker] section of orbit.toml.
          [configuration-reference] quote found
scores    faithfulness: pass · correctness: fail
```

Read it top to bottom and stop at the first step that went wrong. Both quotes are real and both claims match their source, so generation did its job. Search didn't: only 3.x pages reached the prompt, so the model could only give 3.x advice.

### 2. Write one note per trace

Before you have any labels, write a free-text **open note** for each trace. Say what broke first, specific enough that a teammate reading the same trace would write the same thing. "Bad answer" is not a note.

| Trace | Open note |
|---|---|
| issue-4 | 2.8 question, only 3.x pages in the prompt, so it says to edit `orbit.toml`. The fix is `ORBIT_LEASE=900` |
| qa-029 | Asks how often 2.x heartbeats; says to tune `heartbeat_seconds`, which 2.x doesn't have |
| qa-009 | Lists the three `ORBIT_*` variables; never says whether they beat `orbit.ini` |
| qa-004 | Right fix for `ORB-1202`, but it cites the FAQ, so "cites a gold page" fails |
| unans-4 | The docs don't cover AWS Lambda; it pieces an answer together from the SQS and Docker pages |

Read every failing trace and a random handful of passes, because a pass can hide a failure. Stop when new traces stop adding new kinds of note.

### 3. Group the notes into a taxonomy

Put similar notes side by side and name each pile after what broke, so the name points at a fix. Twelve notes from 20 traces (illustrative) made five modes:

```mermaid
flowchart LR
    S["Search and prompt"] -->|"other version's rules"| V["wrong_version"]
    G["Generate"] -->|"answers part of the question"| H["half_answer"]
    G -->|"answers what the docs don't cover"| U["answers_unanswerable"]
    Q["Quote check"] -->|"strikes a true claim"| K["true_claim_struck"]
    E["Eval check"] -->|"right answer, page not on the gold list"| O["cites_other_page"]
```

One mode is a bug in the eval, not in Atlas: for `cites_other_page`, add the page to the case's gold list in the dataset ([Day 43](../../Phase_5_Evaluation_and_Observability/Day_043_eval_datasets/eval_datasets.md)).

> **Watch out:** Don't write the list of modes before you read. A generic label such as "hallucination" finds only what you expected, and it misses issue-4 completely: every claim in it is quoted.

### 4. Rank by frequency × impact

Count alone misleads: `cites_other_page` has the most notes, yet every one of those answers is right. Give each mode an **impact** from 1 to 3 by hand, with a reason you'd defend, and rank by count × impact.

| Mode | Notes | Impact | Why |
|---|---|---|---|
| `wrong_version` | 3 | 3 | Config advice the user acts on, for a file their version ignores |
| `answers_unanswerable` | 1 | 3 | A confident answer the docs never gave |
| `half_answer` | 3 | 2 | The user has to ask again, and the missing part is often the one they needed |
| `true_claim_struck` | 1 | 2 | "I don't know" when the docs do know |
| `cites_other_page` | 4 | 1 | The answer is right; only the eval complains |

### 5. Turn the top mode into a yes/no check

A check for a mode is a yes/no question with a passing and a failing example. Yes/no, because two reviewers drift apart on "3 out of 5" but rarely on "yes". If the record alone can decide, code checks it; if it takes reading, a model judge does.

```text
mode      wrong_version
check     Is every claim true for the Orbit version the question is about?
version   2.x if the question names 2.x, orbit.ini or an ORBIT_* variable;
          otherwise 3.x
pass      2.8 question: "Set ORBIT_LEASE=900, in whole seconds."
fail      2.8 question: "Raise lease_seconds in orbit.toml."
grader    a judge: telling a 2.x claim from a 3.x one takes reading
```

Then fix the mode and re-run the whole set, comparing slice by slice. A version filter on search might lift the 2.x slice from 5 of 8 to 7 of 8 and leave the rest alone (illustrative).

## The code

```python
# script_id: day_044_error_analysis/rank_failure_modes
# run: runs · no installs (standard library only)
from collections import Counter

# One open note per R2 trace that went wrong (12 of the 20 read), each
# tagged with the failure mode its pile was given after grouping.
NOTES = [
    ("issue-4", "wrong_version", "2.8 job runs twice; says edit orbit.toml"),
    ("qa-029", "wrong_version", "2.x heartbeats; says tune heartbeat_seconds"),
    ("qa-001", "wrong_version", "3.x defaults, plus 2.x's tenth-of-lease rule"),
    ("qa-009", "half_answer", "lists ORBIT_* vars; skips: they beat orbit.ini"),
    ("qa-017", "half_answer", "new job ID on replay; skips the attempt count"),
    ("qa-003", "half_answer", "gives the 2.x end of life; skips 2.9.0"),
    ("qa-004", "cites_other_page", "right ORB-1202 fix, cites faq"),
    ("qa-020", "cites_other_page", "right ORB-2001 answer, cites the DLQ page"),
    ("qa-006", "cites_other_page", "right retries=5 count, cites the API page"),
    ("qa-021", "cites_other_page", "right key expiry, cites the DLQ page"),
    ("unans-4", "answers_unanswerable", "Lambda: pieced from SQS and Docker"),
    ("qa-014", "true_claim_struck", "missed cron tick: quote paraphrased"),
]
# Impact, set by hand: 3 = wrong advice the user may act on,
# 2 = the user has to ask again, 1 = the answer is fine, a check complains.
IMPACT = {
    "wrong_version": 3,
    "answers_unanswerable": 3,
    "half_answer": 2,
    "true_claim_struck": 2,
    "cites_other_page": 1,
}

counts = Counter(mode for _, mode, _ in NOTES)
ranked = sorted(counts, key=lambda m: (-counts[m] * IMPACT[m], m))

print(f"{'mode':<22}{'notes':>6}{'impact':>8}{'priority':>10}")
for mode in ranked:
    priority = counts[mode] * IMPACT[mode]
    print(f"{mode:<22}{counts[mode]:>6}{IMPACT[mode]:>8}{priority:>10}")
print("most notes:", counts.most_common(1)[0][0])
print("fix first: ", ranked[0], "then", ranked[1])
```

```text
mode                   notes  impact  priority
wrong_version              3       3         9
half_answer                3       2         6
cites_other_page           4       1         4
answers_unanswerable       1       3         3
true_claim_struck          1       2         2
most notes: cites_other_page
fix first:  wrong_version then half_answer
```

The mode with the most notes ranks third. The top two each get a yes/no check: `wrong_version` uses the one above, and `half_answer` asks "Does the answer cover every part of the question?"

## Quick check

```toy quiz
{"questions": [
  {"q": "Reading 40 traces of a docs assistant, you find 9 right answers that cite a page the eval's gold list lacks, and 4 answers with setup advice for the wrong product version. What do you fix first?",
   "options": ["The 9 citation notes: they're the most frequent", "The wrong-version advice: users act on it, while the 9 answers are already right", "Neither: neither has enough cases yet"],
   "answer": 1, "why": "Rank by count × impact. The citation notes are a bug in the eval's gold list, and fixing the dataset is cheap; wrong advice costs users real time."},
  {"q": "A teammate wants to start error analysis from a fixed list of labels: hallucination, relevance, tone. What's the main risk?",
   "options": ["The labels are too few to count", "You find only the failures you expected and miss product-specific ones", "A model can't apply those labels"],
   "answer": 1, "why": "Name modes after reading the notes. An answer that quotes real docs but gives advice for the wrong version fits none of those labels."},
  {"q": "In a RAG trace, a question about version 2.x of a library retrieved only pages for 3.x, and the answer gives a 3.x setting with correct quotes. Which note is most useful?",
   "options": ["Hallucination", "Bad answer about config", "2.x question; no 2.x page reached the prompt, so it gave 3.x advice"],
   "answer": 2, "why": "A good note names the first step that broke. Here that's search, not generation, which points at the fix."}
]}
```

<details><summary>Go deeper: letting a model draft the piles</summary>

With a few hundred notes, grouping by hand gets slow. A model can draft the piles: give it the notes with their trace ids, ask for 4 to 7 modes, each with a name, a one-line definition and the ids it covers, and return them as structured output ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)).

Treat the draft as a proposal:

- **Check the coverage in code.** Every note should land in exactly one pile; models drop or repeat ids.
- **Rename and merge by hand.** A model favours tidy generic names ("accuracy issues"). Rename each pile after what broke, and merge piles until each one has a fix you could ship.
- **Keep the notes your own.** The open notes are where you learn what the product gets wrong; a model can sort them, but reading the traces is the work.

</details>

## Next

Both top modes need reading, not code, to check; [Day 45: LLM-as-Judge](../../Phase_5_Evaluation_and_Observability/Day_045_llm_as_judge/llm_as_judge.md) turns each into a model-graded yes/no judge.
