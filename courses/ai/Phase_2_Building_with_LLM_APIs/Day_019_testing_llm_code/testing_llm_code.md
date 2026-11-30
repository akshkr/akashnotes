# Testing LLM Code

A one-line tidy-up can break Day 17's re-ask loop without a single crash. Attempt 2 gets the original
prompt with no errors attached, and every call still returns a valid record. Checking by eye means at least 30
paid calls on the gold issues; a test with a fake client catches it in milliseconds, for $0.

## The big picture

```mermaid
flowchart TD
    T["pytest test"] -->|"passes FakeClient(...)"| X["Your code: prompt, parse, checks, re-ask"]
    P["Production"] -->|"passes OpenAI()"| X
    X -->|"client.responses.parse(...)"| Q{"Which client?"}
    Q -->|"fake"| F["Scripted replies: free, instant, same every run"]
    Q -->|"real"| A["OpenAI API: paid, slow, varies"]
```

Most of an LLM app is ordinary code around one network call. A **fake client** is a stand-in with the same
method as the real one: it returns replies you scripted and logs every call. Your code takes the client as
an argument, so a test passes the fake and production passes `OpenAI()`. A **recorded response** is a real
API reply saved to a file once, so a test can replay what the API really sends. New to pytest? Read
[primer A09: pytest & CI](../../Appendix_Primers/A09_pytest_and_ci.md) first.

> **Coming from Software Engineering?** Treat the model like a payment provider. You never charge a real
> card in a unit test: you inject a fake payment client and replay a few saved responses.

## How it works

### 1. Build one fake by hand

Start from what your code reads, not from the whole SDK. Day 17's loop, trimmed, touches only two things:

| Your code does | So the fake needs |
|---|---|
| `client.responses.parse(...)` | a `.responses.parse` method that takes any keyword arguments |
| `resp.output_parsed` | a reply with that attribute, holding an `IssueRecord` |
| (later) `resp.status`, `resp.usage` | those too, once your code reads them ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)) |

For issue #113, queue two replies: a record that claims `ORB-1102`, a code the issue never quotes, then a
clean one. Python's `SimpleNamespace` turns keyword arguments into attributes, so `resp.output_parsed` works
as it does on the SDK's object. A plain dict wouldn't, because the code reads attributes, not keys.

### 2. Put each test on the right layer

```mermaid
flowchart BT
    U["Unit tests: fake client, every branch, free"] -->|"code paths proven"| C["Contract tests: schema and prompt text"]
    C -->|"shapes pinned"| L["Live tests: a few real calls, opt-in"]
    L -->|"API still agrees"| E["Evals: are the answers right? (Day 20)"]
```

Write many tests at the bottom and few at the top. The bottom two layers never call a model, so they give
the same result every run and can block a merge. Contract and snapshot tests save the JSON Schema and the
exact prompt text to a file and fail when either changes by accident.

### 3. Inject the fake and check what it was sent

Day 17's loop builds its own `OpenAI()`, so move that to a `client` parameter; then a test can pass the
fake and read its log of calls. The test for #113 looks at
the last message of call 2. Here is that message with the loop working, and after the tidy-up that resets
`history` to the original prompt:

```text
fake.calls[1]["input"][-1]["content"]
  working:  Fix these problems: ORB-1102 does not appear in the issue
  broken:   orbit doctor fails: heartbeat_seconds (120) <= ...
```

> **Watch out:** Assert on what the fake received, not only on what came back. After the tidy-up, the fake
> still returns the clean record on call 2, so "clean record after 2 attempts" passes. Only the check on
> `fake.calls[1]` fails.

### 4. Replay recorded responses

```mermaid
flowchart TD
    R["Real client, once, with a key"] -->|"save the raw reply"| J["fixtures/issue_113.json"]
    J -->|"a fake network layer answers with it"| S["Real OpenAI SDK, no network"]
    S -->|"parses it as in production"| C["Your code under test"]
```

A hand-built fake is only as accurate as your memory of the SDK. A recorded reply, served through the real
SDK, keeps the shapes honest: if `usage` were shaped differently, the replay test would fail, not
production. The fake network layer is an `httpx2.Client` built on `httpx2.MockTransport`, passed as
`OpenAI(api_key="test", http_client=...)`; the dummy key never leaves your machine.
Commit the file, and re-record it after an SDK upgrade or a schema change.

### 5. Keep live tests behind a marker

A few tests must call the real API, to check that it still accepts your request. A **marker** is a label
such as `@pytest.mark.live` that pytest can select or skip. Configure it once in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
addopts = "-m 'not live'"
markers = ["live: calls the real API (needs a key, costs money)"]
```

`addopts` holds options pytest adds to every run. So `uv run pytest` now skips live tests, and
`uv run pytest -m live` runs only them, because a later `-m` wins. In a
live test, assert the shape and facts the issue states (`orbit_version == "3.0.1"`), never the wording,
which changes every run.

## The code

```python
# script_id: day_019_testing_llm_code/test_retry
# run: runs · uv add pydantic pytest
import os
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
# stand-in: issue #113's title; Day 15 loads issues.jsonl
ISSUE = "orbit doctor fails: heartbeat_seconds (120) <= lease_seconds (300) / 3"

class IssueRecord(BaseModel):  # stand-in: Day 15's schema, trimmed
    type: str
    error_codes: list[str]

def reliable_extract(text, client, max_attempts=3):  # Day 17's loop, trimmed
    history = [{"role": "user", "content": text}]
    for attempt in range(1, max_attempts + 1):
        resp = client.responses.parse(model=MODEL, input=history,
                                      text_format=IssueRecord)
        record = resp.output_parsed
        errors = [f"{code} does not appear in the issue"
                  for code in record.error_codes if code not in text]
        if not errors:
            return record, attempt
        feedback = "Fix these problems: " + "; ".join(errors)
        history = history + [
            {"role": "assistant", "content": record.model_dump_json()},
            {"role": "user", "content": feedback},
        ]
    return record, max_attempts

class FakeClient:
    """Stands in for OpenAI(): returns queued records and logs every call."""
    def __init__(self, *records):
        self.records = list(records)
        self.calls = []
        self.responses = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(output_parsed=self.records.pop(0))

BAD = IssueRecord(type="question", error_codes=["ORB-1102"])
GOOD = IssueRecord(type="question", error_codes=[])

def test_reask_sends_the_error_back():
    fake = FakeClient(BAD, GOOD)
    assert reliable_extract(ISSUE, fake) == (GOOD, 2)
    sent = fake.calls[1]["input"][-1]["content"]  # attempt 2's last message
    assert "ORB-1102" in sent

def test_stops_at_the_cap():
    fake = FakeClient(BAD, BAD, BAD)
    assert reliable_extract(ISSUE, fake) == (BAD, 3)
    assert len(fake.calls) == 3

if __name__ == "__main__":  # dots only: no timings, no warnings summary
    raise SystemExit(pytest.main([__file__, "-qq", "-p", "no:warnings"]))
```

```text
..                                                                       [100%]
```

Each dot is a passing test: both pass with no key and no network. Swap the `history = history + [...]` lines for
`history = [{"role": "user", "content": text}]` and the first test fails on its last line, with the issue
title where the feedback should be.

Cost: $0. The fake answers every call, so nothing reaches a model.

## Quick check

```toy quiz
{"questions": [
  {"q": "Your unit tests pass on your laptop but fail in CI with \"Missing credentials\" from the OpenAI SDK. What's the likely cause?",
   "options": ["The CI runner has no network access", "Some code path builds the real client because a test didn't pass in the fake client", "pytest needs a key to collect tests"],
   "answer": 1, "why": "A unit test should never reach the real client. Leaving the key unset in CI turns that leak into a loud failure instead of a bill."},
  {"q": "A re-ask loop's test fakes the client, gets the clean record back after 2 attempts and asserts that. Someone breaks the loop so attempt 2 resends the original prompt, without the errors. Does the test catch it?",
   "options": ["Yes, because the attempt count changes", "No, because the fake still returns the clean record on call 2", "Yes, because the fake raises on a repeated prompt"],
   "answer": 1, "why": "A fake returns what you queued, whatever it was sent. To catch the bug, assert on what the fake received: the last message of call 2."},
  {"q": "A live test asserts that the model's one-sentence summary equals an exact string. What will happen over time?",
   "options": ["It flakes, because the wording changes from run to run", "It passes forever once it passes once", "It fails every time, because live tests can't assert on output"],
   "answer": 0, "why": "Model wording varies on unchanged code. Assert shapes and facts the source states, and judge quality with evals."}
]}
```

<details><summary>Go deeper: run the suite in GitHub Actions</summary>

The unit and contract layers need no key, so a workflow that runs them on every push is short. Save it as
`.github/workflows/ci.yml`:

```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.3.3
        with:
          enable-cache: true
      - run: uv sync --locked --all-extras --dev
      - run: uv run pytest    # addopts skips live tests
```

Leave `OPENAI_API_KEY` out of this job on purpose. A test that forgets to pass the fake then fails with
"Missing credentials" instead of quietly paying for a call. Pull requests from forks don't receive secrets
anyway, so this job must never need one.

Pin `setup-uv` to a full version: `@v10` doesn't exist, because the action only publishes full versions
from v8 on. Its README goes further and pins a commit SHA.

Live tests can run in a second job on a nightly `schedule`, with `uv run pytest -m live` and the key from a
repository secret. [Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)
adds an eval gate to the same pipeline.

</details>

## Next

Today's tests prove your code handles any reply, not that the model's answers are right;
[Day 20: Your First Eval Set](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md)
measures that.
