# atlas/schemas.py: Days 15, 22, 25, 26 and 28 types (compact). Install: uv add pydantic · No key.
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from atlas.config import DATA_DIR

Component = Literal["core", "scheduler", "flows", "broker-redis", "broker-postgres", "broker-sqs",
                    "cli", "dashboard", "retries", "results", "observability", "auth", "docs"]


class Claim(BaseModel):                 # Day 28: one sentence, the source it cites, a quote from that source
    sentence: str
    doc_id: str
    quote: str


class Answer(BaseModel):                # Day 28: no claims = "I don't know"
    claims: list[Claim]


class Comment(BaseModel):
    author: str
    body: str


class Issue(BaseModel):                 # Day 15, plus the tracker fields R2 falls back on
    id: int
    title: str
    body: str
    state: str = "open"
    labels: list[str] = Field(default_factory=list)
    orbit_version: str | None = None
    error_codes: list[str] = Field(default_factory=list)
    comments: list[Comment] = Field(default_factory=list)


class IssueRecord(BaseModel):           # Day 22's R1 output: same fields and types, descriptions trimmed
    type: Literal["bug", "feature", "question", "docs"]
    components: list[Component] = Field(min_length=1)
    severity: Literal["S1", "S2", "S3", "S4"] | None
    orbit_version: str | None
    python_version: str | None
    error_codes: list[Annotated[str, Field(pattern=r"^ORB-\d{4}$")]]
    summary: str


class DocChunk(BaseModel):              # Day 25: show and cite `text`; `header` is only embedded
    id: str
    doc_id: str
    section: str
    applies_to: str
    text: str
    position: int = 0
    n_tokens: int = 0
    header: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)   # source, allowed_groups, R1 fields


@dataclass(frozen=True)
class Hit:                              # Day 26: higher score = better
    chunk: DocChunk
    score: float


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_issues(path: Path | None = None) -> list[Issue]:
    return [Issue.model_validate(r) for r in load_jsonl(path or DATA_DIR / "issues" / "issues.jsonl")]
