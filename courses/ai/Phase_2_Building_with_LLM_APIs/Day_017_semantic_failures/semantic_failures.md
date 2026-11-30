# Handling Semantic Failures: Validate, Re-ask, Bound

Strict mode guarantees a record's shape, not its truth. Issue #113 is a question that quotes no error code, yet Day 16's extractor can return `error_codes: ["ORB-1102"]` and `severity: "S3"` for it, and both pass Pydantic.

## The big picture

```mermaid
flowchart TD
    I["Issue text"] --> P["Parse into a record (Day 16)"]
    P --> C{"Facts check out in code?"}
    C -->|"yes"| R["Return the record"]
    C -->|"no"| A{"Attempts left?"}
    A -->|"yes"| F["Re-ask: the record plus its errors"]
    F --> P
    A -->|"no"| N["Return it flagged needs_review"]
```

A **semantic check** is plain code that compares a record's values with the source text. A **re-ask** sends the record back with the errors it broke and asks for a fixed one. An **attempt cap** ends the loop: a record that still fails goes out with `needs_review` set, so a person checks it.

> **Coming from Software Engineering?** It's a form API that answers 422 with one message per bad field. A good client fixes those fields and resubmits; a client that resubmits forever is a bug.

## How it works

### 1. Check one record by hand

Here is a record of the kind Day 16's extractor can return for #113 (illustrative), held against the issue's own text:

| Field | Record says | The issue says | Verdict |
|---|---|---|---|
| `error_codes` | `["ORB-1102"]` | no ORB code anywhere | ✘ |
| `severity` | `"S3"` | it's a question, so null | ✘ |
| `orbit_version` | `"3.0.1"` | `orbit doctor` prints "orbit 3.0.1" | ✔ |
| `python_version` | `"3.11.8"` | the same line: "python 3.11.8" | ✔ |

ORB-1102 is a real Orbit code (WorkerHeartbeatLost), so a list of known codes would pass it. Only the rule "every code appears in the issue text" catches it. Each rule is a few lines of code, with no model and no cost, so a unit test can cover it.

### 2. Re-ask only what code can name

| Failure | Example | What to do |
|---|---|---|
| A wrong fact the text can correct | ORB-1102 on #113 | Re-ask with the error |
| A fact the issue never states | #10 names no version | Accept null; don't ask for one |
| A refusal | the reply holds a refusal, not JSON | Stop and flag it |
| A network or rate-limit error | a timeout, 429 or 5xx | Leave it to the SDK (step 5) |
| A bad request | 400 or 401 | Fix the code or the key; never retry |

Re-ask only when your code can say exactly what's wrong. A refusal won't change on a second ask, so a re-ask pays twice for the same "no".

### 3. Re-ask with the error as feedback

A re-ask continues the conversation, as in [Day 8: Messages, Roles & Conversation State](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md). The model sees the issue, then its own record, then your errors as a new user message:

```text
user:       # orbit doctor fails: heartbeat_seconds (120) <= ...
assistant:  {"severity": "S3", "error_codes": ["ORB-1102"], ...}
user:       Fix these problems and return the full record:
            - ORB-1102 does not appear in the issue
            - severity must be set for bugs and null otherwise
            Use null when the issue doesn't state a fact.
```

Attempt 2 comes back with `error_codes: []` and `severity: null` (illustrative), and every check passes.

> **Watch out:** Feedback must name the field, the bad value and the rule, and leave null as a way out. "Try again" tends to get the same record back at twice the cost. "orbit_version is required" on #10 pushes the model to invent one, often the latest release, 3.2.1.

### 4. Cap the attempts

```mermaid
stateDiagram-v2
    [*] --> Attempt1
    Attempt1 --> Done: checks pass
    Attempt1 --> Attempt2: errors, so re-ask
    Attempt2 --> Done: checks pass
    Attempt2 --> Attempt3: errors, so re-ask
    Attempt3 --> Done: checks pass
    Attempt3 --> NeedsReview: errors remain
    Attempt1 --> NeedsReview: refusal
```

Three attempts means the first try plus two re-asks. Failures are correlated: a model that misread the issue twice will likely misread it a third time, and each re-ask re-sends the whole, growing conversation. At the cap, return the last record with its open errors and `needs_review` set. A batch never dies on one issue, and it never ships a bad record silently. The Day 22 capstone (R1) adds a dollar cap too: it stops once an issue has cost $0.01.

### 5. Keep two tiers of retries

```mermaid
flowchart TD
    L["Tier 2: the re-ask loop, up to 3 attempts"] -->|"each attempt"| S["Tier 1: the SDK, 1 try + 3 retries"]
    S -->|"timeout, 429, 5xx"| S
    S -->|"a record"| K{"Checks pass?"}
    K -->|"no: wrong content"| L
    K -->|"yes"| D["Done"]
```

The SDK ([Day 12: The OpenAI SDK in Production Code](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)) retries the network; your loop retries the content. Kept apart, the worst case is 3 attempts × 4 tries = 12 requests. Wrap both in a decorator that runs them up to 3 times and it becomes 36. Backoff, fallbacks and circuit breakers belong to [Day 84: Reliability: Backoff, Fallbacks & LLM Gateways](../../Phase_9_Production/Day_084_reliability_fallbacks/reliability_fallbacks.md).

## The code

```python
# script_id: day_017_semantic_failures/reliable_extract
# run: needs key · uv add "openai>=3.46,<4" pydantic
import os
from dataclasses import dataclass
from typing import Literal
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
RULES = "Extract the facts. Severity is for bugs only. Use null if not stated."
# stand-in: issue #113, trimmed; Day 15 loads issues.jsonl
ISSUE = """I raised the heartbeat interval. Now `orbit doctor` fails:
✔ orbit 3.0.1, python 3.11.8
✘ worker: heartbeat_seconds (120) <= lease_seconds (300) / 3
What is this check protecting against? Is it safe to ignore?"""

class IssueRecord(BaseModel):  # stand-in: Day 15's schema, trimmed
    type: Literal["bug", "feature", "question", "docs"]
    severity: Literal["S1", "S2", "S3", "S4"] | None
    orbit_version: str | None
    error_codes: list[str]

@dataclass
class ExtractResult:
    record: IssueRecord | None
    attempts: int
    errors: list[str]
    needs_review: bool

def semantic_errors(rec: IssueRecord, text: str) -> list[str]:
    errors = [f"{code} does not appear in the issue"
              for code in rec.error_codes if code not in text]
    if (rec.severity is None) == (rec.type == "bug"):
        errors.append("severity must be set for bugs and null otherwise")
    if rec.orbit_version and rec.orbit_version not in text:
        errors.append(f"orbit_version {rec.orbit_version} is not stated")
    return errors

def reliable_extract(text: str, max_attempts: int = 3) -> ExtractResult:
    client = OpenAI(timeout=30.0, max_retries=3)  # tier 1: the network
    history = [{"role": "user", "content": text}]
    for attempt in range(1, max_attempts + 1):
        resp = client.responses.parse(model=MODEL, instructions=RULES,
                                      input=history, text_format=IssueRecord)
        record = resp.output_parsed
        if resp.status == "incomplete":  # cut off (Day 16): a failed try
            errors = ["the reply was cut off"]
            continue
        if record is None:  # a refusal: feedback can't fix a "no"
            return ExtractResult(None, attempt, ["refusal"], True)
        errors = semantic_errors(record, text)
        print(f"attempt {attempt}: {errors or 'checks pass'}")
        if not errors:
            return ExtractResult(record, attempt, [], False)
        bullets = "\n".join(f"- {e}" for e in errors)
        feedback = (f"Fix these problems and return the full record:\n"
                    f"{bullets}\nUse null when the issue doesn't state a fact.")
        history += [{"role": "assistant", "content": record.model_dump_json()},
                    {"role": "user", "content": feedback}]
    return ExtractResult(record, max_attempts, errors, True)  # tier 2 gave up

print(reliable_extract(ISSUE))
```

```text
Output pending: filled from a recorded run.
```

Look for one `attempt` line per record checked, then an `ExtractResult` with the record, the attempt count and `needs_review`. The model often gets #113 right first time, so one line is a normal result. To measure the upgrade, run it over the 30 gold issues and count records with errors on attempt 1 versus at the end. [Day 22: Capstone R1: The Extractor](../../Phase_2_Building_with_LLM_APIs/Day_022_capstone_r1_extractor/capstone_r1_extractor.md) builds an async version, `areliable_extract()`.

Cost: well under $0.01 on gpt-6-luna: each attempt is a few hundred tokens in at $0.10 per 1M and a few hundred out, reasoning included, at $0.50 per 1M (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An extractor returns error_codes [\"ORB-1102\"] for an issue whose text quotes no error code, and the record passes its Pydantic schema. What catches the mistake?",
   "options": ["A stricter JSON schema", "A code check that every listed code appears in the issue text", "A higher max_retries on the SDK client"],
   "answer": 1, "why": "The value has the right type, so no schema can reject it. Only a check against the source text can."},
  {"q": "A re-ask loop answers every failed check with \"That's wrong, try again.\" What's the likely result?",
   "options": ["The model fixes the field that was wrong", "The same record comes back, and you've paid for two calls", "The SDK treats it as a network error and retries"],
   "answer": 1, "why": "The model can't tell which field is wrong. Useful feedback names the field, the bad value and the rule."},
  {"q": "A teammate wraps a 3-attempt re-ask loop in a generic decorator that runs it up to 3 times. The SDK client inside has max_retries=3. What's the worst case for one record?",
   "options": ["12 requests", "36 requests", "9 requests"],
   "answer": 1, "why": "3 runs × 3 attempts × 4 SDK tries (1 + 3 retries) = 36. Let the SDK retry the network and the loop retry the content, and add no third layer."}
]}
```

## Next

Every re-ask is another paid call that someone may be waiting on; [Day 18: Cost & Latency Engineering: Caching, Batch & Budgets](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md) puts a price and a clock on each one.
