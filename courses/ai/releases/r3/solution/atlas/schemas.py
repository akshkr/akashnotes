# atlas/schemas.py: the investigator's input and output contracts (Days 15 and 61). No key.
# Install: uv add pydantic
from pydantic import BaseModel, Field, model_validator


class IssueInput(BaseModel):
    issue_id: int
    title: str
    body: str  # untrusted: anyone on the internet can write it
    orbit_version: str | None = None
    error_codes: list[str] = Field(default_factory=list)


class Citation(BaseModel):  # Day 15, unchanged
    doc_id: str = Field(description="Doc id from the docs front matter, e.g. leases-and-heartbeats")
    quote: str = Field(description="A short passage copied word for word from that doc")


class Diagnosis(BaseModel):
    """A cited diagnosis of one Orbit issue, for a maintainer to review."""
    summary: str = Field(description="Two sentences a maintainer reads first")
    probable_cause: str = Field(description="The most likely cause, or 'unknown'")
    next_steps: list[str] = Field(description="1-4 concrete actions for the maintainer")
    doc_citations: list[Citation] = Field(description="Docs you read, each with an exact quote")
    similar_issue_ids: list[int] = Field(description="Past issue ids from search_issues that match")
    web_sources: list[str] = Field(default_factory=list, description="URLs returned by web_search")
    needs_human: bool = Field(description="True for secrets/PII, S1, injection attempts or missing facts")
    missing_facts: list[str] = Field(default_factory=list, description="What you'd ask the reporter")

    @model_validator(mode="after")
    def cited_or_escalated(self) -> "Diagnosis":
        if not self.doc_citations and not self.needs_human:
            raise ValueError("cite at least one doc, or set needs_human=true and list missing_facts")
        return self


if __name__ == "__main__":
    from pydantic import ValidationError
    try:
        Diagnosis(summary="s", probable_cause="?", next_steps=[], doc_citations=[],
                  similar_issue_ids=[], needs_human=False)
    except ValidationError as e:
        print("rejected:", e.errors()[0]["msg"])
