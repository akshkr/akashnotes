# tests/test_r1.py: Day 19's fake-client tests, now async, plus pipeline tests. No key, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest -q
import asyncio
import copy
import json
from types import SimpleNamespace

import httpx2
import openai
import pytest

from atlas.extract import areliable_extract
from atlas.pipeline import run_pipeline
from atlas.prompts.registry import seed
from atlas.schemas import DocFacts, IssueRecord, load_issues

seed()                                  # prompt files must exist before the first extraction
ISSUE = next(i for i in load_issues() if i.id == 1)   # "2.8.0: `--concurrency` flag is ignored..."
GOOD = IssueRecord(type="bug", components=["cli"], severity="S3", orbit_version="2.8.0",
                   python_version="3.11.9", error_codes=[],
                   summary="On 2.8.0 the --concurrency flag is ignored when ORBIT_CONCURRENCY is set.")
SAFE = IssueRecord(type="question", components=["core"], severity=None, orbit_version=None,
                   python_version=None, error_codes=[], summary="Passes the semantic checks on any issue.")


def fake_parsed(record, *, input_tokens: int = 500, output_tokens: int = 80) -> SimpleNamespace:
    """A parse() reply with exactly the attributes atlas reads (Day 19, plus usage details)."""
    part = SimpleNamespace(type="output_text", text=record.model_dump_json())
    details = SimpleNamespace(cached_tokens=0, cache_write_tokens=0)
    return SimpleNamespace(
        id="resp_fake", model="gpt-6-luna", status="completed", incomplete_details=None,
        output_parsed=record, output=[SimpleNamespace(type="message", content=[part])],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                              input_tokens_details=details))

class AsyncFakeClient:
    """Stands in for AsyncOpenAI. `reply(kwargs)` picks each answer, so finish order doesn't matter."""

    def __init__(self, reply, delay_s: float = 0.0) -> None:
        self.reply, self.delay_s, self.calls = reply, delay_s, []
        self.in_flight = self.max_in_flight = 0
        self.responses = SimpleNamespace(parse=self._parse)     # mirrors client.responses.parse

    async def _parse(self, **kwargs: object) -> object:
        self.calls.append(copy.deepcopy(kwargs))
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(self.delay_s)                    # yields to other tasks, like a network wait
            out = self.reply(kwargs)
            if isinstance(out, BaseException):
                raise out
            return out
        finally:
            self.in_flight -= 1


def test_reask_sends_the_errors_back():
    replies = [fake_parsed(GOOD.model_copy(update={"error_codes": ["ORB-1102"]})), fake_parsed(GOOD)]
    fake = AsyncFakeClient(lambda kw: replies.pop(0))
    result = asyncio.run(areliable_extract(ISSUE, client=fake))
    assert (result.record, result.attempts, result.needs_review) == (GOOD, 2, False)
    assert "ORB-1102" in fake.calls[1]["input"][-1]["content"]
    assert result.provenance["prompt"] == "extract_issue@v1"

def test_one_failure_does_not_sink_the_run(tmp_path):
    timeout = openai.APITimeoutError(request=httpx2.Request("POST", "https://api.openai.com/v1/responses"))

    def reply(kw):
        return timeout if kw["input"][0]["content"].startswith(f"# {ISSUE.title}") else fake_parsed(SAFE)
    run = asyncio.run(run_pipeline("issues", limit=6, concurrency=3, out_dir=tmp_path,
                                   client=AsyncFakeClient(reply)))
    assert (run.n, run.ok, run.failed) == (6, 5, 1)
    assert len((tmp_path / "issue_records.jsonl").read_text().splitlines()) == 6


def test_semaphore_bounds_calls_in_flight(tmp_path):
    fake = AsyncFakeClient(lambda kw: fake_parsed(SAFE), delay_s=0.01)
    asyncio.run(run_pipeline("issues", limit=12, concurrency=3, out_dir=tmp_path, client=fake))
    assert fake.max_in_flight == 3


def test_budget_stops_cleanly(tmp_path):
    fake = AsyncFakeClient(lambda kw: fake_parsed(SAFE))         # $0.00009 per call on gpt-6-luna
    run = asyncio.run(run_pipeline("issues", limit=5, concurrency=1, budget_usd=0.0002,
                                   out_dir=tmp_path, client=fake))
    assert (run.ok, run.skipped) == (2, 3)


def test_doc_record_mixes_code_and_model(tmp_path):
    facts = DocFacts(components=["core"], summary="Leases let Orbit recover jobs from crashed workers.")
    asyncio.run(run_pipeline("docs", ids={"leases-and-heartbeats"}, out_dir=tmp_path,
                             client=AsyncFakeClient(lambda kw: fake_parsed(facts))))
    rec = json.loads((tmp_path / "doc_records.jsonl").read_text())["record"]
    assert rec["applies_to"] == "all" and "ORB-1101" in rec["error_codes"]
    assert "worker.lease_seconds" in rec["config_keys"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
