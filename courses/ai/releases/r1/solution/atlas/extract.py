# atlas/extract.py: Days 16-17 + Day 19's client= seam, now async. Plus docs -> DocRecord.
# Install: uv add "openai>=3.46,<4" pydantic · Env: OPENAI_API_KEY only with a real client.
import functools
import re
import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ValidationError

from atlas.config import settings_for
from atlas.llm import log_call, tracker
from atlas.prompts.registry import Prompt, load_prompt
from atlas.schemas import COMPONENT_HELP, DocFacts, DocPage, DocRecord, Issue, IssueRecord

KNOWN_CODES = frozenset(f"ORB-{n}" for n in (1001, 1002, 1101, 1102, 1201, 1202, 1301, 1401, 1402, 1501,
                                             1502, 1503, 1601, 1701, 1702, 1801, 1802, 1901, 2001, 2101))
KNOWN_VERSIONS = frozenset({"2.8.0", "2.9.0", "3.0.0", "3.0.1", "3.0.3", "3.1.0", "3.1.2", "3.2.0", "3.2.1"})


class ExtractionError(Exception):
    def __init__(self, reason: Literal["refusal", "incomplete"], response=None, detail: str = "",
                 cost_usd: float = 0.0) -> None:            # refused and cut-off calls are billed too
        super().__init__(f"{reason}: {detail}")
        self.reason, self.response, self.cost_usd = reason, response, cost_usd


@dataclass
class ExtractResult:
    record: BaseModel | None = None          # IssueRecord or DocRecord
    attempts: int = 0
    errors: list[str] = field(default_factory=list)
    cost_usd: float = 0.0
    needs_review: bool = True
    provenance: dict = field(default_factory=dict)   # model, effort, prompt@version, sha

@functools.cache
def active_prompt(name: str) -> tuple[Prompt, str]:
    """Load and render once per process: one run uses one prompt version, recorded on every row."""
    prompt = load_prompt(name)
    return prompt, prompt.render(glossary="\n".join(f"{c} = {d}" for c, d in COMPONENT_HELP.items()))


def provenance(prompt_name: str, model: str | None = None) -> dict:
    prompt, _ = active_prompt(prompt_name)
    s = settings_for(prompt.meta, model=model)
    return {"model": s.model, "effort": s.effort, "prompt": prompt.ref, "sha": prompt.sha}


async def aparse(items: str | list, schema: type[BaseModel], *, client, prompt_name: str,
                 model: str | None = None) -> tuple[BaseModel, float]:
    """Day 19's parse_issue, awaited. Returns (parsed, cost); raises ExtractionError."""
    _, instructions = active_prompt(prompt_name)
    prov, t0 = provenance(prompt_name, model), time.perf_counter()
    try:
        resp = await client.responses.parse(
            model=prov["model"], instructions=instructions, input=items, text_format=schema,
            reasoning={"effort": prov["effort"]}, max_output_tokens=25_000)
    except ValidationError as err:           # strict mode fixes the shape, so this is cut-off JSON
        raise ExtractionError("incomplete", detail="truncated JSON") from err
    cost = tracker.record(resp)
    log_call(resp, label=prompt_name, latency_s=time.perf_counter() - t0, cost_usd=cost, extra=prov)
    if resp.status == "incomplete":
        raise ExtractionError("incomplete", resp, str(resp.incomplete_details.reason), cost)
    refusals = [p.refusal for item in resp.output if item.type == "message"
                for p in item.content if p.type == "refusal"]
    if refusals:
        raise ExtractionError("refusal", resp, refusals[0], cost)
    if resp.output_parsed is None:
        raise ExtractionError("incomplete", resp, "no final answer", cost)
    return resp.output_parsed, cost

def issue_to_input(issue: Issue) -> str:
    """Title, body and comments. Never the labels: they are the answer key."""
    parts = [f"# {issue.title}", issue.body]
    parts += [f"--- comment by {c.author} ---\n{c.body}" for c in issue.comments]
    return "\n\n".join(parts)


def semantic_errors(record: IssueRecord, issue: Issue) -> list[str]:
    """Day 17's checks: valid JSON can still be wrong."""
    text, errors = issue_to_input(issue), []
    for code in record.error_codes:
        if code not in KNOWN_CODES or code not in text:
            errors.append(f"{code} does not appear in the issue; list only codes quoted in it")
    if (record.severity is None) == (record.type == "bug"):
        errors.append("severity must be set for bugs and null for every other type")
    if record.orbit_version and (record.orbit_version not in KNOWN_VERSIONS or record.orbit_version not in text):
        errors.append(f"orbit_version {record.orbit_version} is not stated; use null if unsure")
    return errors


async def aextract_issue(issue: Issue, *, client, model: str | None = None) -> IssueRecord:
    """One shot, no re-ask (Day 16). In a notebook: `await aextract_issue(issue, client=ac)`."""
    record, _ = await aparse(issue_to_input(issue), IssueRecord, client=client,
                             prompt_name="extract_issue", model=model)
    return record

async def areliable_extract(issue: Issue, *, client, max_attempts: int = 3, max_usd: float = 0.01,
                            model: str | None = None) -> ExtractResult:
    """Day 17's loop, awaited: parse -> semantic checks -> re-ask with the errors, bounded."""
    result = ExtractResult(provenance=provenance("extract_issue", model))
    history: list = [{"role": "user", "content": issue_to_input(issue)}]
    while result.attempts < max_attempts and result.cost_usd < max_usd:
        result.attempts += 1
        try:
            record, cost = await aparse(history, IssueRecord, client=client,
                                        prompt_name="extract_issue", model=model)
        except ExtractionError as err:        # transport errors propagate to the pipeline
            result.cost_usd += err.cost_usd
            result.errors = [str(err)]
            if err.reason == "refusal":
                return result                  # re-asking won't change a refusal
            continue
        result.cost_usd += cost
        result.record, result.errors = record, semantic_errors(record, issue)
        if not result.errors:
            result.needs_review = False
            return result
        feedback = "Fix these problems and return the full record:\n" + "\n".join(
            f"- {e}" for e in result.errors) + "\nUse null when the issue doesn't state a fact."
        history = [*history, {"role": "assistant", "content": record.model_dump_json()},
                   {"role": "user", "content": feedback}]
    return result

ERROR_CODE = re.compile(r"\bORB-\d{4}\b")
CONFIG_KEYS = {"broker": ["url"], "worker": ["concurrency", "prefetch", "lease_seconds", "heartbeat_seconds"],
               "retries": ["max_attempts", "backoff", "max_delay_seconds"], "results": ["backend", "ttl_days"],
               "dashboard": ["auth", "oidc_issuer", "oidc_client_id"],
               "telemetry": ["otlp_endpoint", "service_name"], "limits": ["max_payload_kb"]}


def config_keys_in(body: str) -> list[str]:
    """orbit.toml keys a page mentions, as section.key: `key` in backticks or a `key = ...` line."""
    return [f"{s}.{k}" for s, keys in CONFIG_KEYS.items() for k in keys
            if re.search(rf"`(?:{s}\.)?{k}`|^\s*{k}\s*=", body, re.M)]


async def aextract_doc(page: DocPage, *, client, model: str | None = None) -> ExtractResult:
    """Front matter and regexes fill most of a DocRecord; the model writes summary + components."""
    result = ExtractResult(attempts=1, provenance=provenance("extract_doc", model))
    try:
        facts, result.cost_usd = await aparse(f"# {page.title}\n\n{page.body}", DocFacts,
                                              client=client, prompt_name="extract_doc", model=model)
    except ExtractionError as err:
        result.cost_usd, result.errors = err.cost_usd, [str(err)]
        return result
    result.record = DocRecord(
        doc_id=page.id, title=page.title, section=page.section, applies_to=page.applies_to,
        components=facts.components, error_codes=sorted(set(ERROR_CODE.findall(page.body))),
        config_keys=config_keys_in(page.body), summary=facts.summary)
    result.needs_review = False
    return result
