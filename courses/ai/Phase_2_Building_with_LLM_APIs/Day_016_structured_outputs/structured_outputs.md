# Structured Outputs: Native JSON Schema & Extraction

Ask for JSON in the prompt, and some replies won't be JSON you can use. One opens with "Sure! Here's the JSON:", another writes `"severity": "high"` where Orbit only has S1 to S4. Day 15's Pydantic model catches both, but every catch is a wasted call.

## The big picture

```mermaid
flowchart TD
    P["IssueRecord class (Day 15)"] -->|"the SDK turns it into"| S["Strict JSON Schema"]
    S -->|"sent with the request"| M["Model"]
    M -->|"can only write JSON that fits"| J["JSON text"]
    J -->|"the SDK validates it"| R["Typed IssueRecord"]
```

**Structured outputs** move the contract from the prompt into the API: you send a JSON Schema with the request, and the reply must match it. **Strict mode** is the switch that makes the match a guarantee. The model still chooses the values, but it can't step outside the shape.

> **Coming from Software Engineering?** Prompted JSON is parsing a string a partner promised to format. Structured outputs are a typed RPC contract: like a gRPC reply, the shape comes from a schema file, not from a promise.

## How it works

### 1. Prompted JSON breaks

Ask for "JSON with the keys type, severity, …" and validate with [Day 15's model](../../Phase_2_Building_with_LLM_APIs/Day_015_pydantic_for_llms/pydantic_for_llms.md). These four replies are the usual failures, and each is a Pydantic error:

| The reply | Pydantic error |
|---|---|
| `Sure! Here's the JSON: {…}` | `json_invalid` |
| the JSON inside a Markdown fence | `json_invalid` |
| `"severity": "high"` | `literal_error` |
| no `orbit_version` key at all | `missing` |

You want all four to be impossible.

### 2. The schema the model receives

Pass the class to `responses.parse()` as `text_format`, and the SDK sends this with the request (trimmed; the SDK's real output for `IssueRecord`):

```json
{"type": "json_schema", "strict": true, "name": "IssueRecord",
 "schema": {"type": "object", "additionalProperties": false,
   "required": ["type", "components", "severity",
                "orbit_version", "error_codes", "summary"],
   "properties": {
     "severity": {"anyOf": [{"enum": ["S1", "S2", "S3", "S4"]},
                            {"type": "null"}],
                  "description": "Bugs only: S1 outage, … null otherwise"},
     "…": "five more fields"}}}
```

Each Day 15 habit becomes a rule here. `Literal` becomes `enum`, so `"high"` can't be written. Every field is `required` and no extra keys are allowed, so nothing goes missing and nothing is invented. Each `description` travels with its field as prompt text.

Older code uses legacy JSON mode, `{"type": "json_object"}`: the reply always parses, but it can have any keys, so step 1's `"high"` and missing key still get through.

### 3. Parse into a typed record

Trace issue #176: "Long nightly export job runs twice: ORB-1101 LeaseExpired then a second worker picks it up … Orbit 3.1.2, Python 3.11, Redis." Send it to `client.responses.parse(text_format=IssueRecord, …)` and read `resp.output_parsed`. A good run returns the same facts as the maintainers' answer in Orbit's gold file (summary shortened):

```json
{"type": "bug",
 "components": ["core"],
 "severity": "S3",
 "orbit_version": "3.1.2",
 "error_codes": ["ORB-1101"],
 "summary": "A nightly export runs twice after ORB-1101 LeaseExpired …"}
```

No `json.loads`, no regex to strip fences. `output_parsed` is an `IssueRecord`, so `resp.output_parsed.severity` is typed and your editor completes it.

### 4. Refusals and the incomplete status

The shape is guaranteed only when the model finishes. A call can end three other ways, and `output_parsed` is `None` in two of them:

```mermaid
flowchart TD
    C["responses.parse()"] -->|"raises ValidationError"| T["JSON cut off mid-way"]
    C -->|"returns"| S{"status is incomplete?"}
    S -->|"yes"| I["Stopped before any JSON: read incomplete_details.reason"]
    S -->|"no"| F{"A refusal part in the message?"}
    F -->|"yes"| X["Refused: log part.refusal"]
    F -->|"no"| OK["output_parsed is your IssueRecord"]
```

A **refusal** is the model declining to answer, usually for safety reasons: the message holds a part of type `refusal` instead of JSON. #176 won't trigger one, but user-written text will some day.

> **Watch out:** `max_output_tokens` caps the model's hidden reasoning and the JSON together. Set it too low and the JSON is cut off, so `parse()` raises before you can read `status`, and the call is still billed. Leave headroom: 25,000 is the starting point OpenAI suggests.

### 5. Extraction patterns

Strict mode makes every field required, so the schema must offer an honest way to say "not stated". These choices in `IssueRecord` do the most work:

| Pattern | In `IssueRecord` | Why |
|---|---|---|
| `X \| None` for facts that may be absent | `orbit_version: str \| None` | `null` means "not stated"; a Python default doesn't make a field optional |
| `null`, never an `"unknown"` value | not `"unknown"` in the severity enum | `"unknown"` looks like data: it groups and sorts in dashboards |
| Enums for labels | `type`, `severity`, `components` | `"Bug"` and `"redis"` can't appear; code can `match` on the values |
| Lists for things that repeat | `error_codes: list[ErrorCode]` | Issue #109 quotes two codes; `[]` is a clean "none" |
| Facts first, summary last | `summary` is the last field | Keys come out in schema order, so the facts are context for the summary |

\#176 states its version, so it gets `"3.1.2"`. Orbit has 20 vague issues that state almost nothing, and on those a bare required string invites a guess such as `3.2.1`, the current release. The `null` option plus a description saying "null when not stated" is what keeps the field empty.

## When to use it

| Who reads the reply | Use |
|---|---|
| Code (extraction, routing, scoring) | Structured outputs |
| A person, as free text | Plain text: an `answer: str` field adds nothing |
| A person, token by token in a chat UI ([Day 13](../../Phase_2_Building_with_LLM_APIs/Day_013_streaming/streaming.md)) | Plain text: half a JSON object isn't worth showing |

## The code

```python
# script_id: day_016_structured_outputs/extract_issue
# run: needs key · uv add "openai>=3.46,<4" pydantic
import os
from typing import Annotated, Literal

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
ErrorCode = Annotated[str, Field(pattern=r"^ORB-\d{4}$")]
Component = Literal["core", "scheduler", "flows", "broker-redis",
                    "broker-postgres", "broker-sqs", "cli", "dashboard",
                    "retries", "results", "observability", "auth", "docs"]

class IssueRecord(BaseModel):  # Day 15's, plus components and summary
    model_config = ConfigDict(extra="forbid")
    type: Literal["bug", "feature", "question", "docs"]
    components: list[Component]
    severity: Literal["S1", "S2", "S3", "S4"] | None = Field(
        description="Bugs only: S1 outage, S2 major breakage, "
                    "S3 has a workaround, S4 cosmetic. null otherwise")
    orbit_version: str | None = Field(
        description="Full Orbit version, e.g. 3.1.2. null when not stated")
    error_codes: list[ErrorCode] = Field(
        description="ORB-NNNN codes quoted in the issue. [] if none")
    summary: str = Field(description="One English sentence")

# stand-in: issue #176, shortened (Day 15's load_issues() reads the file)
ISSUE = """# Long nightly export job runs twice: ORB-1101 LeaseExpired
`export_ledger` runs nightly and takes 7-9 minutes. Every few nights
the export file is written twice. Logs from the two workers:
WARN orbit.worker w-2c91 ORB-1101 LeaseExpired lease_seconds=300
INFO orbit.worker w-88ae started export_ledger attempt=2
Orbit 3.1.2, Python 3.11, Redis."""
RULES = ("Extract the facts of this Orbit issue from its text only. "
         "Use null when a fact is not stated. Never guess.")

try:
    resp = OpenAI().responses.parse(
        model=MODEL, instructions=RULES, input=ISSUE,
        text_format=IssueRecord, reasoning={"effort": "low"},
        max_output_tokens=25_000)
except ValidationError:  # strict mode fixes the shape, so: cut off
    raise SystemExit("JSON cut off: raise max_output_tokens")

print("status:", resp.status)
for item in resp.output:
    if item.type != "message":
        continue
    for part in item.content:
        if part.type == "refusal":
            print("refused:", part.refusal)
if resp.status == "incomplete":
    print("reason:", resp.incomplete_details.reason)
elif resp.output_parsed is not None:
    print(resp.output_parsed.model_dump_json(indent=2))
```

```text
Output pending: filled from a recorded run.
```

Look for `status: completed` and a record whose six fields match step 3. Then delete `Orbit 3.1.2,` from `ISSUE` and run it again: `orbit_version` should come back `null`, not a guess.

Cost: well under $0.01 on gpt-6-luna, a few hundred tokens in at $0.10 per 1M and out at $0.50 per 1M (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An extractor asks for JSON in the prompt and validates replies with Pydantic. About one reply in ten fails: some aren't valid JSON, others say severity \"high\" where only S1 to S4 are allowed. What fixes both at the source?",
   "options": ["Strip Markdown fences with a regex before parsing", "Send the schema with structured outputs, so the reply must be JSON that fits", "Switch on JSON mode, which guarantees the reply is valid JSON"],
   "answer": 1, "why": "With a strict schema the model can only write JSON that matches it, enum values included. A regex fixes one symptom; JSON mode guarantees valid JSON, but not your fields or values."},
  {"q": "A structured-outputs call returns, and output_parsed is None. The status is completed. What is the likely cause?",
   "options": ["The model refused: the message holds a refusal part instead of JSON", "The schema has too many fields", "The JSON didn't match the schema, so the SDK dropped it"],
   "answer": 0, "why": "A refusal carries a refusal part, not JSON, so there is nothing to parse. A mismatch can't happen in strict mode, and cut-off JSON raises instead."},
  {"q": "Extracted records show orbit_version \"3.2.1\", the current release, on vague bug reports that never mention a version. The field is a plain required string. What change helps most?",
   "options": ["Add \"unknown\" as an allowed value", "Make it str | None, described as \"null when not stated\"", "Give it a Python default of \"\""],
   "answer": 1, "why": "Strict mode makes every field required, so the model must write something. A null option plus a clear description gives it an honest way to leave the field empty; \"unknown\" would look like data in dashboards."}
]}
```

<details><summary>Go deeper: strict-mode limits</summary>

`text_format` fills in `required` and `additionalProperties: false` for you, but some Python types still break strict mode. A schema you write by hand (a raw `text={"format": {"type": "json_schema", "strict": True, …}}` request, or one kept in config) must follow every rule itself. As of 2026-11 ([verify in the guide](https://developers.openai.com/api/docs/guides/structured-outputs)):

| Rule | What it means for your models |
|---|---|
| The root is an object, not `anyOf` | Wrap a union in a field. `text_format=A \| B` fails before any request with `TypeError: Unsupported response_format type` |
| Every property is `required` | "Optional" is `X \| None`; a default doesn't change it |
| `additionalProperties: false` on every object | No `dict[str, X]` fields: use a list of key-value models |
| At most 5,000 properties and 10 levels of nesting | A tree that deep usually means two extraction jobs |
| At most 1,000 enum values, and 120,000 characters across names and enum values | 13 components is fine; a 5,000-item catalogue belongs in retrieval |
| `$defs` and recursion are allowed | Nested Pydantic models arrive as `$ref`s |

Some value rules do work in strict mode: `pattern`, `format` (`date-time`, `date`, `email`, `uuid` and more), `minimum` and `maximum`, `minItems` and `maxItems`. A `pattern` on error codes makes them *look* right, but it can't prove a code appears in the issue. That check is code's job.

</details>

## Next

A strict schema guarantees the shape, but not that `ORB-1101` is really in the issue or that S3 is the right severity; [Day 17: Handling Semantic Failures: Validate, Re-ask, Bound](../../Phase_2_Building_with_LLM_APIs/Day_017_semantic_failures/semantic_failures.md) checks the values in code and re-asks with the errors.
