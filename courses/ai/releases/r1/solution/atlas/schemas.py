# atlas/schemas.py: Day 15's schema library (compact) + DocPage/DocRecord + loaders.
# Install: uv add pydantic · Env: ORBIT_DATA (optional) · No key.
import json
from pathlib import Path
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from atlas.config import DATA_DIR

IssueType = Literal["bug", "feature", "question", "docs"]
Severity = Literal["S1", "S2", "S3", "S4"]
Component = Literal["core", "scheduler", "flows", "broker-redis", "broker-postgres", "broker-sqs",
                    "cli", "dashboard", "retries", "results", "observability", "auth", "docs"]
ErrorCode = Annotated[str, Field(pattern=r"^ORB-\d{4}$")]
COMPONENT_HELP = {
    "core": "queues, workers, leases, job execution", "scheduler": "cron schedules and delays",
    "flows": "Flows, steps and step state", "broker-redis": "the Redis broker",
    "broker-postgres": "the Postgres broker", "broker-sqs": "the SQS broker", "cli": "the orbit command",
    "dashboard": "the web UI", "retries": "retry policy and backoff", "results": "the result backend",
    "observability": "metrics and tracing", "auth": "dashboard login and OIDC",
    "docs": "the documentation itself"}
assert set(get_args(Component)) == set(COMPONENT_HELP), "glossary and schema drifted apart"


class Comment(BaseModel):
    author: str
    body: str


class Issue(BaseModel):                 # compact: the keys Atlas reads; extra keys are ignored
    id: int
    title: str
    body: str
    comments: list[Comment] = Field(default_factory=list)

class IssueRecord(BaseModel):
    """The facts Atlas extracts from one issue. Fields mirror eval/extraction_gold.jsonl."""
    model_config = ConfigDict(extra="forbid")
    type: IssueType = Field(description="bug, feature, question or docs")
    components: list[Component] = Field(min_length=1, description="Every Orbit component the issue is about")
    severity: Severity | None = Field(description="Bugs only: S1 outage/data loss, S2 major breakage, "
                                      "S3 has a workaround, S4 cosmetic. null otherwise")
    orbit_version: str | None = Field(description="Full Orbit version, e.g. 3.1.2. null when not stated")
    python_version: str | None = Field(description="Python version as written. null when not stated")
    error_codes: list[ErrorCode] = Field(description="ORB-NNNN codes quoted in the issue or its comments")
    summary: str = Field(description="One or two English sentences: symptom, trigger, version")


class DocPage(BaseModel):               # NEW: one docs/*.md file, front matter + body
    id: str
    title: str
    section: str
    applies_to: Literal["2.x", "3.x", "all"]
    updated: str
    body: str


class DocFacts(BaseModel):              # NEW: the only part of a DocRecord the model writes
    model_config = ConfigDict(extra="forbid")
    components: list[Component] = Field(min_length=1, description="Orbit components this page documents")
    summary: str = Field(description="One or two sentences: what a reader learns from this page")


class DocRecord(BaseModel):             # NEW: R2 (Day 34) attaches this to every chunk as metadata
    doc_id: str
    title: str
    section: str
    applies_to: Literal["2.x", "3.x", "all"]
    components: list[Component]
    error_codes: list[str]
    config_keys: list[str]
    summary: str

def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_issues(path: Path | None = None) -> list[Issue]:
    return [Issue.model_validate(row) for row in load_jsonl(path or DATA_DIR / "issues" / "issues.jsonl")]


def parse_doc(text: str) -> DocPage:
    """Docs open with '---' front matter: 'key: value' lines for id, title, section, applies_to, updated."""
    _, front, body = text.split("---\n", 2)
    pairs = (line.split(": ", 1) for line in front.strip().splitlines())
    meta = {k: v.strip().strip('"') for k, v in pairs}      # some pages quote values: "3.x"
    return DocPage(**meta, body=body.strip())


def load_docs(path: Path | None = None) -> list[DocPage]:
    return [parse_doc(p.read_text(encoding="utf-8")) for p in sorted((path or DATA_DIR / "docs").glob("*.md"))]


if __name__ == "__main__":
    gold = load_jsonl(DATA_DIR / "eval" / "extraction_gold.jsonl")
    records = [IssueRecord.model_validate({k: v for k, v in g.items() if k != "issue_id"}) for g in gold]
    docs = load_docs()
    print(f"{len(load_issues())} issues · {len(docs)} docs · {len(records)} gold records valid")
    print(docs[0].id, docs[0].section, docs[0].applies_to)
