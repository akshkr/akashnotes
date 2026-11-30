# atlas/schemas.py: R3's contracts (Day 61; field descriptions trimmed) plus the R4 additions below.
# Building on your own R3 project? Add only the R4 block. Install: uv add pydantic · No key needed.
from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class IssueInput(BaseModel):
    issue_id: int
    title: str
    body: str  # untrusted: anyone on the internet can write it
    orbit_version: str | None = None
    error_codes: list[str] = Field(default_factory=list)


class Citation(BaseModel):
    doc_id: str
    quote: str


class Diagnosis(BaseModel):  # R3's output
    summary: str
    probable_cause: str
    next_steps: list[str]
    doc_citations: list[Citation]
    similar_issue_ids: list[int]
    web_sources: list[str] = Field(default_factory=list)
    needs_human: bool
    missing_facts: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def cited_or_escalated(self) -> "Diagnosis":
        if not self.doc_citations and not self.needs_human:
            raise ValueError("cite at least one doc, or set needs_human=true and list missing_facts")
        return self


# --- R4 additions ---
class TriageDecision(BaseModel):  # Day 65's model; mirrors eval/triage_gold.jsonl
    labels: list[str]
    duplicate_of: int | None
    needs_human: bool
    reply_points: list[str]


class ReplyDraft(BaseModel):
    body_md: str           # markdown; safe_markdown() runs before anyone sees it
    citations: list[str]   # doc ids


ActionKind = Literal["add_labels", "link_duplicate", "post_comment"]  # no close, no delete: by type


class ProposedAction(BaseModel):
    kind: ActionKind
    issue_id: int
    payload: dict
    idempotency_key: str   # derived from content: the same action always gets the same key

    @classmethod
    def make(cls, kind: ActionKind, issue_id: int, payload: dict) -> "ProposedAction":
        blob = json.dumps({"kind": kind, "issue_id": issue_id, "payload": payload}, sort_keys=True)
        return cls(kind=kind, issue_id=issue_id, payload=payload,
                   idempotency_key=hashlib.sha256(blob.encode()).hexdigest()[:16])


class TriageProposal(BaseModel):  # Day 77's /v1/triage returns a subset of these fields
    issue_id: int
    labels: list[str]
    duplicate_of: int | None
    needs_human: bool
    reply_draft: str
    actions: list[ProposedAction]
    requires_approval: bool = True
    flags: list[str] = Field(default_factory=list)  # pii, moderation, injection, unreadable, ...


if __name__ == "__main__":
    a, b = (ProposedAction.make("add_labels", 20, {"labels": ["type:bug"]}) for _ in range(2))
    print("same content, same key:", a.idempotency_key == b.idempotency_key)
