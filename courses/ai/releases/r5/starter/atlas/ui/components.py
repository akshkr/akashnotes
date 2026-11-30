# atlas/ui/components.py: Day 80's generative-UI cards: a registry, validation, safe HTML templates.
# Install: uv add "openai>=3.46" pydantic   No key needed: this file validates and renders only.
import html
import json
import logging
import re
from collections.abc import Callable
from typing import Literal
from urllib.parse import urlsplit

from openai import pydantic_responses_function_tool
from pydantic import BaseModel, Field, ValidationError

log = logging.getLogger("atlas.ui")

class AgentEvent(BaseModel):            # compact copy of Day 77's envelope (atlas/api/events.py)
    seq: int = 0
    type: Literal["status", "token", "tool_call", "tool_result", "citation", "component",
                  "final", "error", "cancelled", "done"]
    data: dict = Field(default_factory=dict)

class IssueCard(BaseModel):
    """One Orbit issue: number, title, state, labels and link."""
    issue_id: int
    title: str
    state: Literal["open", "closed"]
    labels: list[str]
    url: str

class Citation(BaseModel):              # compact copy of Day 15 / Day 28
    doc_id: str
    quote: str

class CitationList(BaseModel):
    """The Orbit docs an answer relied on, each with the passage quoted."""
    citations: list[Citation]

class DuplicateCandidate(BaseModel):
    issue_id: int
    title: str
    confidence: Literal["high", "medium", "low"]
    reason: str

class DuplicateCandidates(BaseModel):
    """Earlier issues that may describe the same problem as issue_id, best match first."""
    issue_id: int
    candidates: list[DuplicateCandidate]

class ConfigDiff(BaseModel):
    """A before/after config change, such as orbit.ini (2.x) to orbit.toml (3.x)."""
    before: str
    after: str
    notes: list[str]

class ApprovalArgs(BaseModel):          # typed, not `dict`: strict tools need closed objects
    issue_id: int
    value: str                          # the label, the duplicate's number, or the reply text

class ApprovalRequest(BaseModel):
    """Ask a maintainer to approve one write action. Showing it never executes anything."""
    action: Literal["add_label", "mark_duplicate", "post_reply"]
    args: ApprovalArgs
    risk: Literal["low", "high"]

VERSION = 1                             # bump when a props model changes shape
COMPONENTS: dict[str, type[BaseModel]] = {
    m.__name__: m for m in (IssueCard, CitationList, DuplicateCandidates, ConfigDiff, ApprovalRequest)}

def tool_name(component: str) -> str:
    """IssueCard -> show_issue_card. Derived, so tools and registry can't drift apart."""
    return "show_" + re.sub(r"(?<!^)(?=[A-Z])", "_", component).lower()

TOOL_TO_COMPONENT = {tool_name(n): n for n in COMPONENTS}

def component_tools() -> list[dict]:
    """One strict function tool per registered component, built from its props model."""
    return [pydantic_responses_function_tool(m, name=tool_name(n), description=f"Display a {n}. {m.__doc__}")
            for n, m in COMPONENTS.items()]

MAX_ROWS, MAX_CHARS = 10, 800           # a card is not a data dump

def _cap(value):
    """Truncate long strings and lists before validation, so one runaway call can't flood the page."""
    if isinstance(value, str):
        return value if len(value) <= MAX_CHARS else value[:MAX_CHARS] + "…"
    if isinstance(value, list):
        return [_cap(v) for v in value[:MAX_ROWS]]
    if isinstance(value, dict):
        return {k: _cap(v) for k, v in value.items()}
    return value

def fallback_markdown(component: str, arguments: str) -> str:
    """Plain text any client can show. The client still renders it through its safe sink (Day 79)."""
    try:
        fields = json.loads(arguments)
    except json.JSONDecodeError:
        fields = None
    lines = [f"- {k}: {str(v)[:200]}" for k, v in fields.items()] if isinstance(fields, dict) else []
    return f"(Couldn't draw the {component} card, showing plain text.)\n" + "\n".join(lines[:MAX_ROWS])

def to_ui_event(name: str, arguments: str, seq: int = 0) -> AgentEvent:
    """Tool call -> validated `component` event, or a `token` event carrying a text fallback."""
    component = TOOL_TO_COMPONENT.get(name, name)        # accepts show_issue_card or IssueCard
    model = COMPONENTS.get(component)
    try:
        if model is None:
            raise KeyError(f"unknown component {component!r}")
        props = model.model_validate(_cap(json.loads(arguments)))
    except (KeyError, json.JSONDecodeError, ValidationError) as exc:
        log.warning("component miss %s: %s", component, exc)   # count these: it's an eval signal
        return AgentEvent(seq=seq, type="token", data={
            "text": fallback_markdown(component, arguments), "fallback": True,
            "reason": type(exc).__name__})
    return AgentEvent(seq=seq, type="component",
                      data={"name": component, "version": VERSION, "props": props.model_dump()})

ALLOWED_HOSTS = frozenset({"docs.orbit.example", "issues.orbit.example"})
ISSUES_URL, DOCS_URL = "https://issues.orbit.example/", "https://docs.orbit.example/"

def is_allowed_url(url: str) -> bool:
    """Compact Day 71 rule: https only, exact host match, no user@host tricks."""
    try:
        parts = urlsplit(url.strip())
        parts.port                                    # raises ValueError on a malformed port
    except ValueError:
        return False
    return parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS and parts.username is None

def esc(value: object) -> str:
    return html.escape(str(value), quote=True)        # quote=True makes it safe inside attributes

def link(url: str, text: str) -> str:
    """A link only if the URL passes the allow-list; otherwise the words, as plain text."""
    if not is_allowed_url(url):
        return esc(text)
    return f'<a href="{esc(url)}" rel="noopener noreferrer nofollow">{esc(text)}</a>'

def _issue(n: int) -> str:
    return link(f"{ISSUES_URL}{n}", f"#{n}")          # n is a validated int, not model text

def _doc(doc_id: str) -> str:
    return link(DOCS_URL + doc_id, doc_id) if re.fullmatch(r"[a-z0-9-]+", doc_id) else esc(doc_id)

def _issue_card(p: IssueCard) -> str:
    labels = " ".join(f'<span class="label">{esc(x)}</span>' for x in p.labels)
    return f"<h3>{_issue(p.issue_id)} {link(p.url, p.title)}</h3><p>{esc(p.state)} {labels}</p>"

def _citations(p: CitationList) -> str:
    return "<ol>" + "".join(f"<li>{_doc(c.doc_id)}: {esc(c.quote)}</li>" for c in p.citations) + "</ol>"

def _duplicates(p: DuplicateCandidates) -> str:
    rows = "".join(f"<tr><td>{_issue(c.issue_id)}</td><td>{esc(c.title)}</td>"
                   f"<td>{esc(c.confidence)}</td><td>{esc(c.reason)}</td></tr>" for c in p.candidates)
    return (f"<h3>Possible duplicates of {_issue(p.issue_id)}</h3><table><tr><th>Issue</th>"
            f"<th>Title</th><th>Confidence</th><th>Why</th></tr>{rows}</table>")

def _config_diff(p: ConfigDiff) -> str:
    notes = "".join(f"<li>{esc(n)}</li>" for n in p.notes)
    return f"<pre>{esc(p.before)}</pre><p>becomes</p><pre>{esc(p.after)}</pre><ul>{notes}</ul>"

def _approval(p: ApprovalRequest) -> str:
    # Inert buttons: no inline handlers. The host wires them to POST /v1/approvals.
    return (f"<p>Atlas asks to <b>{esc(p.action)}</b> on {_issue(p.args.issue_id)}: "
            f"{esc(p.args.value)} (risk: {esc(p.risk)})</p>"
            '<button type="button" data-decision="approve">Approve</button>'
            '<button type="button" data-decision="reject">Reject</button>')

TEMPLATES: dict[str, Callable[..., str]] = {
    "IssueCard": _issue_card, "CitationList": _citations, "DuplicateCandidates": _duplicates,
    "ConfigDiff": _config_diff, "ApprovalRequest": _approval}

def render_html(name: str, props: dict) -> str:
    """Validate again (never trust the wire), then fill a fixed template. Failures render as text."""
    model, template = COMPONENTS.get(name), TEMPLATES.get(name)
    try:
        if model is None or template is None:
            raise KeyError(name)
        body = template(model.model_validate(_cap(props)))
    except (KeyError, ValidationError):
        return f'<div class="atlas-fallback">{esc(f"[{name}: this card cannot be displayed]")}</div>'
    return f'<div class="atlas-card" data-component="{esc(name)}">{body}</div>'

if __name__ == "__main__":
    tool = component_tools()[2]
    print(tool["name"], tool["strict"], sorted(tool["parameters"]["properties"]))
    args = json.dumps({"issue_id": 161, "candidates": [
        {"issue_id": 143, "title": "3.1.0: reconnect storm after Redis failover",
         "confidence": "high", "reason": "Same ORB-1001 flood after failover"}]})
    event = to_ui_event("show_duplicate_candidates", args, seq=1)
    print(event.type, event.data["name"])
    print(render_html(event.data["name"], event.data["props"])[:160], "...")
    print(to_ui_event("show_issue_card", '{"issue_id": 1, "labels": "bug"}').data["text"])
