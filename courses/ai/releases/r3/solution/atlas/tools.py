# atlas/tools.py: one registry for every investigator tool (Days 35-38, 39-40).
# Install: uv add "openai>=3.46,<4" "mcp>=2.3" pydantic langchain-core
# Env: ORBIT_DATA · ATLAS_DOCS_BACKEND=mcp|local · ATLAS_WEB=1 (+ OPENAI_API_KEY) for web search
# Services: none. search_docs starts atlas/mcp_server.py (Day 40) over stdio when that file exists.
from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Callable

from langchain_core.utils.function_calling import convert_to_openai_tool
from mcp import Client, StdioServerParameters
from pydantic import BaseModel, Field, ValidationError

from atlas.config import DATA_DIR, MODEL, STATE_DIR, WEB_ENABLED, WEB_SEARCH_FEE_USD
from atlas.llm import cost_usd, get_client
from atlas.schemas import Diagnosis, IssueInput


class TransientToolError(Exception):
    """The same call may work in a moment (busy database, dropped connection)."""


class PermanentToolError(Exception):
    """The same call will fail again: change the arguments or the plan."""


@dataclass
class ToolSpec:  # built on Days 36-37
    name: str
    fn: Callable[..., object]
    args_model: type[BaseModel]
    description: str
    side_effect: bool = False
    enabled: bool = True

    def schema(self) -> dict:  # OpenAI function format; bind_tools accepts it
        spec = convert_to_openai_tool(self.args_model)
        spec["function"].update(name=self.name, description=self.description)
        return spec


REGISTRY: dict[str, ToolSpec] = {}


def tool(args_model: type[BaseModel], *, side_effect: bool = False, enabled: bool = True) -> Callable:
    def register(fn: Callable) -> Callable:
        REGISTRY[fn.__name__] = ToolSpec(fn.__name__, fn, args_model, (fn.__doc__ or "").strip(),
                                         side_effect, enabled)
        return fn
    return register


def envelope_ok(data: object) -> dict:  # Day 37's envelope
    return {"ok": True, "data": data}


def envelope_err(kind: str, message: str, hint: str | None = None) -> dict:
    return {"ok": False, "error": {"kind": kind, "message": message[:300],
                                   "retryable": kind == "transient",
                                   "hint": hint or "Fix the arguments or try another tool."}}


def dispatch(name: str, args: dict) -> tuple[dict, bool]:
    """Run one model-requested call. Never raises. Side effects are refused: approval is a graph node."""
    spec = REGISTRY.get(name)
    if spec is None or not spec.enabled:
        return envelope_err("unknown_tool", f"No tool {name!r}. Use only the tools you were given."), False
    if spec.side_effect:
        return envelope_err("denied", f"{name} needs a maintainer; put it in next_steps instead."), False
    try:
        return envelope_ok(spec.fn(**spec.args_model.model_validate(args).model_dump())), True
    except ValidationError as e:  # before ValueError: ValidationError is a ValueError
        return envelope_err("bad_args", str(e)), False
    except (TimeoutError, ConnectionError, TransientToolError) as e:
        return envelope_err("transient", f"{type(e).__name__}: {e}"), False
    except (PermanentToolError, LookupError, ValueError) as e:
        return envelope_err("permanent", str(e)), False
    except Exception as e:  # the model gets a message it can act on, not a stack trace
        return envelope_err("unknown", f"{type(e).__name__}: {e}"), False


def model_tools() -> list[dict]:
    return [s.schema() for s in REGISTRY.values() if s.enabled and not s.side_effect]


def _rows(sql: str, *args: object) -> list[tuple]:  # built on Day 37: read-only, busy = transient
    uri = f"file:{DATA_DIR / 'issues' / 'orbit.db'}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
            return db.execute(sql, args).fetchall()
    except sqlite3.OperationalError as e:
        raise (TransientToolError if "locked" in str(e) else PermanentToolError)(str(e)) from e


def issue_exists(issue_id: int) -> bool:
    return bool(_rows("SELECT 1 FROM issues WHERE id = ?", issue_id))


def read_issue(issue_id: int) -> IssueInput:
    found = _rows("SELECT title, body, orbit_version, error_codes FROM issues WHERE id = ?", issue_id)
    if not found:
        raise LookupError(f"No Orbit issue #{issue_id}")
    title, body, version, codes = found[0]
    return IssueInput(issue_id=issue_id, title=title, body=body, orbit_version=version,
                      error_codes=json.loads(codes))


class SearchIssuesArgs(BaseModel):
    query: str = Field(description="Keywords from the issue, e.g. 'lease heartbeat long job'")


@tool(SearchIssuesArgs)
def search_issues(query: str) -> list[dict]:
    """Keyword search over past Orbit issues: id, title, state, duplicate_of, best match first."""
    words = re.findall(r"[a-z0-9-]{3,}", query.lower())[:8] or [query.lower()]
    score = " + ".join(["(lower(title || ' ' || body) LIKE ?)"] * len(words))
    likes = [f"%{w}%" for w in words]  # parameterised: the model never writes SQL (Day 35)
    rows = _rows(f"SELECT id, title, state, duplicate_of FROM issues WHERE ({score}) > 0 "
                 f"ORDER BY ({score}) DESC, id LIMIT 5", *likes, *likes)
    return [dict(zip(("id", "title", "state", "duplicate_of"), r)) for r in rows]


@cache
def _docs() -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted((DATA_DIR / "docs").glob("*.md"))}


DOC_IDS = frozenset(p.stem for p in (DATA_DIR / "docs").glob("*.md"))


def doc_text(doc_id: str) -> str:
    return _docs()[doc_id]


def _meta(doc_id: str) -> dict:  # front matter lines look like "applies_to: 2.x"
    head = doc_text(doc_id).split("---")[1]
    return dict(ln.split(": ", 1) for ln in head.strip().splitlines() if ": " in ln)


class DocArgs(BaseModel):
    doc_id: str = Field(description="Doc id from search_docs, e.g. 'leases-and-heartbeats'")
    heading: str | None = Field(default=None, description="Only the section whose heading has this text")


@tool(DocArgs)
def get_doc_section(doc_id: str, heading: str | None = None) -> dict:
    """Read an Orbit doc page (or one section of it). Read a page before you cite it."""
    if doc_id not in DOC_IDS:  # an allowlist also blocks '../' tricks
        raise LookupError(f"Unknown doc_id {doc_id!r}. Call search_docs for ids.")
    lines = doc_text(doc_id).split("---", 2)[2].splitlines()  # drop the front matter
    start, end = 0, len(lines)
    if heading:
        hits = [i for i, ln in enumerate(lines) if ln.startswith("#") and heading.lower() in ln.lower()]
        if not hits:
            raise LookupError(f"No heading containing {heading!r} in {doc_id}.")
        start = hits[0]
        end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    return {"doc_id": doc_id, "applies_to": _meta(doc_id).get("applies_to"),
            "text": "\n".join(lines[start:end]).strip()[:3000]}

MCP_SERVER = Path(os.environ.get("ATLAS_MCP_SERVER", "atlas/mcp_server.py"))  # Day 40's server
BACKEND_USED = {"mcp": 0, "local": 0}


async def _mcp_search(query: str, k: int) -> list[dict]:
    # The stdio child inherits only HOME, PATH, USER and a few more, so pass ORBIT_DATA explicitly.
    env = {**os.environ, "ORBIT_DATA": str(DATA_DIR.resolve())}
    params = StdioServerParameters(command=sys.executable, args=[str(MCP_SERVER)], env=env)
    async with Client(params, read_timeout_seconds=15.0) as client:
        result = await client.call_tool("search_docs", {"query": query, "k": k})
    if result.is_error:
        raise PermanentToolError(" ".join(getattr(c, "text", "") for c in result.content))
    return (result.structured_content or {}).get("result", [])  # a list return arrives as {"result": [...]}


def _local_search(query: str, k: int) -> list[dict]:  # keyword stand-in for Index.search (Day 52)
    words = re.findall(r"[a-z0-9-]{3,}", query.lower())
    scored = sorted(((sum(t.lower().count(w) for w in words), d) for d, t in _docs().items()), reverse=True)
    return [{"doc_id": d, "title": _meta(d).get("title"), "applies_to": _meta(d).get("applies_to")}
            for s, d in scored[:k] if s]


class SearchDocsArgs(BaseModel):
    query: str = Field(min_length=2, description="Keywords, e.g. 'lease heartbeat expiry'")
    k: int = Field(default=3, ge=1, le=8, description="How many pages")


@tool(SearchDocsArgs)
def search_docs(query: str, k: int = 3) -> list[dict]:
    """Find Orbit doc pages by keyword, best first. Read one with get_doc_section before citing it."""
    if os.environ.get("ATLAS_DOCS_BACKEND", "mcp") == "mcp" and MCP_SERVER.exists():
        try:
            hits = asyncio.run(_mcp_search(query, k))
            BACKEND_USED["mcp"] += 1
            return hits
        except Exception as exc:  # crashed, hung, or the server printed to stdout: degrade
            print(f"search_docs: MCP failed ({type(exc).__name__}); local fallback", file=sys.stderr)
    BACKEND_USED["local"] += 1
    return _local_search(query, k)

TOOL_COSTS = {"web_search": 0.0}
SUBMIT = "submit_diagnosis"


class WebArgs(BaseModel):
    query: str = Field(description="A short public-web query. Never paste issue text: it may hold secrets")


@tool(WebArgs, enabled=WEB_ENABLED)
def web_search(query: str) -> dict:
    """Search the public web (paid per call). Use only after docs and past issues came up empty."""
    resp = get_client().responses.create(model=MODEL, input=query,
                                         tools=[{"type": "web_search", "search_context_size": "low"}])
    searches = sum(1 for i in resp.output if i.type == "web_search_call" and i.action.type == "search")
    TOOL_COSTS["web_search"] += searches * WEB_SEARCH_FEE_USD + cost_usd(
        MODEL, resp.usage.input_tokens, resp.usage.output_tokens)
    urls = [a.url for item in resp.output if item.type == "message" for part in item.content
            if part.type == "output_text" for a in part.annotations if a.type == "url_citation"]
    return {"summary": resp.output_text[:1200], "urls": urls[:5]}


class MockTracker:  # built on Day 37: side effects become JSONL lines, never real tracker writes
    def __init__(self, path: str | Path = STATE_DIR / "tracker_actions.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def actions(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text().splitlines()] if self.path.exists() else []

    def _write(self, action: dict) -> dict:
        with self.path.open("a") as f:
            f.write(json.dumps(action) + "\n")
        return action

    def add_label(self, issue_id: int, label: str) -> dict:  # set semantics, as on Day 37
        action = {"action": "add_label", "issue_id": issue_id, "label": label}
        return {**action, "changed": False} if action in self.actions() else {**self._write(action), "changed": True}

    def post_comment(self, issue_id: int, body: str) -> dict:
        return self._write({"action": "post_comment", "issue_id": issue_id, "body": body})


class CommentArgs(BaseModel):
    issue_id: int
    body: str


class LabelArgs(BaseModel):
    issue_id: int
    label: str


@tool(CommentArgs, side_effect=True)
def post_comment(issue_id: int, body: str) -> dict:
    """Post a public comment. Never offered to the model in R3."""
    return MockTracker().post_comment(issue_id, body)


@tool(LabelArgs, side_effect=True)
def add_label(issue_id: int, label: str) -> dict:
    """Add a label. Never offered to the model in R3."""
    return MockTracker().add_label(issue_id, label)


def submit_tool() -> dict:
    spec = convert_to_openai_tool(Diagnosis)
    spec["function"].update(name=SUBMIT, description="Finish: your cited diagnosis. Call it exactly once.")
    return spec


if __name__ == "__main__":
    print(sorted(REGISTRY), "-> offered:", [t["function"]["name"] for t in model_tools()])
    print(dispatch("post_comment", {"issue_id": 22, "body": "hi"})[0]["error"]["kind"])
    print([h["doc_id"] for h in search_docs("lease heartbeat expiry")], BACKEND_USED)
