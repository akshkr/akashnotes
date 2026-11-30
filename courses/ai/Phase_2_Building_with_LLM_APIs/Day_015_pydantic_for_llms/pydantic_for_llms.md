# Pydantic for LLM Apps

Valid JSON from a model can still hold the wrong data. Atlas asked for the facts of issue 176 and got
`"error_codes": "ORB-1101"`, a string where a list belonged. Nothing failed until a dashboard counted 8
error codes for one issue.

## The big picture

```mermaid
flowchart TD
    R["Model reply (text)"] -->|"model_validate_json"| P["IssueRecord rules"]
    P -->|"every field passes"| T["Typed IssueRecord"]
    T -->|"safe to use"| C["Your code"]
    P -->|"any field fails"| E["ValidationError: which field, and why"]
    E -->|"log it or re-ask"| X["Handled at the boundary"]
```

Treat a model's reply like a request from a client you don't control: check it where it enters. A
**Pydantic model** is a Python class whose type hints are the rules for each field; Atlas's is
`IssueRecord`. **Validation** checks a reply against those rules. It returns a typed object, or raises one
**`ValidationError`** that lists every failing field at once.

> **Coming from Software Engineering?** Pydantic is TypeScript types enforced at runtime, like validating a
> request body at your API's edge. If you've used `zod` or `marshmallow`, the ideas carry over.

## How it works

### 1. Valid JSON, wrong data

```mermaid
sequenceDiagram
    participant M as Model
    participant A as Atlas
    participant D as Dashboard
    M->>A: {"severity": "high", "error_codes": "ORB-1101"}
    A->>A: json.loads succeeds, no error
    A->>D: passes the dict on
    D->>D: loops over error_codes
    Note over D: counts O, R, B, -, 1, 1, 0, 1 as 8 codes
```

`json.loads` only checks that the text is well-formed JSON. Looping over a string gives its characters, so
the bug shows up far from the reply that caused it. `"high"` slips through too, though Orbit's severities
are S1 to S4.

### 2. Write the rules as a class

Each part of a Pydantic model turns one rule from issue 176 into code ([primer
A3](../../Appendix_Primers/A03_python_for_this_course.md) covers `Literal` and `Annotated`):

| Part | The rule it states | For issue 176 |
|---|---|---|
| `Literal[...]` | One of a fixed set of values | `severity` is `"S1"` to `"S4"` |
| `X \| None` | The value may be `null` ("not stated") | `orbit_version` is `"3.1.2"` or `null` |
| `list[X]` | A JSON array, each item checked as `X` | `error_codes` is `["ORB-1101"]` |
| `Field(...)` | Extra limits and a description | `pattern=r"^ORB-\d{4}$"` on each code, via `Annotated` |
| `@field_validator` | Your own check, in a function | a version must start with `2.` or `3.` |

`IssueRecord.model_validate_json(reply)` parses the text and checks it in one call. A validator can also fix
cosmetic slips before the check runs (`mode="before"`), such as uppercasing `orb-1101`.

### 3. Decide how forgiving to be

Three defaults matter most for model output:

| The reply sends | Pydantic's default | For model output |
|---|---|---|
| `"duplicate_of": "37"` for an `int` | **Coercion**: converts it to `37` | Fine for numbers, but a `bool` also accepts `"yes"`. Use `strict=True` where that could hide a mistake |
| an invented key, `"priority": "P1"` | Drops it without a word | `ConfigDict(extra="forbid")` makes it an error |
| no `orbit_version` key at all | `str \| None` fails: "Field required" | Keep it: a missing key means the model skipped the field |

**Coercion** means converting a compatible value to the declared type. `str | None` means the key must be
there, with a value or `null`.

> **Watch out:** `orbit_version: str | None = None` adds a default, and the key becomes optional. A reply
> that skips the field then passes in silence, so give model-written fields no default.

### 4. Descriptions become what the model sees

`IssueRecord.model_json_schema()` turns the class into a **JSON Schema**, a standard JSON description of a
JSON shape. Here's the `severity` field from today's code:

```json
"severity": {
  "anyOf": [
    {"enum": ["S1", "S2", "S3", "S4"], "type": "string"},
    {"type": "null"}
  ],
  "description": "Bugs only: S1 outage to S4 cosmetic. null otherwise",
  "title": "Severity"
}
```

On [Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md), the
SDK sends this schema with the request. So each `description` is an instruction pinned to one field: write
it for the model, not for a code reviewer. One class now writes the contract and checks every reply against
it.

## The code

```python
# script_id: day_015_pydantic_for_llms/check_replies
# run: runs · uv add pydantic
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic import field_validator

ErrorCode = Annotated[str, Field(pattern=r"^ORB-\d{4}$")]


class IssueRecord(BaseModel):
    """Facts Atlas extracts from one issue (R1 has all seven fields)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["bug", "feature", "question", "docs"]
    severity: Literal["S1", "S2", "S3", "S4"] | None = Field(
        description="Bugs only: S1 outage to S4 cosmetic. null otherwise"
    )
    orbit_version: str | None = Field(description="e.g. 3.1.2, or null")
    error_codes: list[ErrorCode]

    @field_validator("orbit_version")
    @classmethod
    def known_release(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("2.", "3.")):
            raise ValueError("Orbit versions start with 2. or 3.")
        return v


# Three replies a model might send for issue 176.
REPLIES = {
    "good": '{"type": "bug", "severity": "S3", '
    '"orbit_version": "3.1.2", "error_codes": ["ORB-1101"]}',
    "wrong data": '{"type": "bug", "severity": "high", '
    '"orbit_version": "3.1.2", "error_codes": "ORB-1101"}',
    "wrong shape": '{"type": "bug", "severity": "S3", '
    '"orbit_version": "v3.1.2", "priority": "P1"}',
}

for name, reply in REPLIES.items():
    try:
        record = IssueRecord.model_validate_json(reply)
        print(f"{name}: ok, {record.error_codes} on {record.orbit_version}")
    except ValidationError as err:
        print(f"{name}: {err.error_count()} errors")
        for e in err.errors():
            where = ".".join(str(part) for part in e["loc"])
            print(f"  {where}: {e['msg']}")

schema = IssueRecord.model_json_schema()
print("\nrequired in the schema:", schema["required"])
```

```text
good: ok, ['ORB-1101'] on 3.1.2
wrong data: 2 errors
  severity: Input should be 'S1', 'S2', 'S3' or 'S4'
  error_codes: Input should be a valid array
wrong shape: 3 errors
  orbit_version: Value error, Orbit versions start with 2. or 3.
  error_codes: Field required
  priority: Extra inputs are not permitted

required in the schema: ['type', 'severity', 'orbit_version', 'error_codes']
```

Each bad reply fails at the boundary, with every problem named by field, not only the first. The schema
lists all four fields as required, `null`-able ones included. The full set of Atlas schemas lives in
[the R1 folder](../../releases/r1/). The code needs no API key and costs nothing.

## Quick check

```toy quiz
{"questions": [
  {"q": "A model's reply passes json.loads, but your dashboard shows 8 error codes for an issue that quotes one: ORB-1101. What's the likely cause?",
   "options": ["The model repeated the code eight times", "error_codes came back as a string, and looping over it gave its characters", "json.loads split the code into pieces"],
   "answer": 1, "why": "\"ORB-1101\" has 8 characters. A list[str] field in a Pydantic model would have rejected the string at the boundary instead."},
  {"q": "A model sometimes leaves out orbit_version, yet your Pydantic model never complains. The field is declared orbit_version: str | None = None. Why?",
   "options": ["The = None default makes the key optional, so a missing key passes", "str | None accepts a value of any type", "Pydantic treats a missing key and null as the same thing"],
   "answer": 0, "why": "str | None alone means the key must be present, with a value or null. The default lets it be absent, which hides a model that skipped the field."},
  {"q": "A model keeps adding a key you never asked for, \"priority\": \"P1\", and your Pydantic model drops it without a word. What makes it an error instead?",
   "options": ["strict=True", "model_config = ConfigDict(extra=\"forbid\")", "Field(description=...) on every field"],
   "answer": 1, "why": "By default Pydantic ignores unknown keys. extra=\"forbid\" rejects them, so an invented field shows up as \"Extra inputs are not permitted\"."}
]}
```

## Next

Pydantic catches a bad reply after the fact; [Day 16: Structured Outputs: Native JSON Schema &
Extraction](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md) sends
the schema with the request, so the model answers in that shape.
