# atlas/ui/app.py: Day 79's chat UI, a thin client of the API. It holds no model key.
# Install: uv add gradio httpx2 markdown-it-py   Env: ATLAS_API_URL (default http://localhost:8000)
# atlas/ui/main.py builds R5's UI on these helpers (tests: tests/test_ui.py, no server needed).
from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Iterable, Iterator
from typing import Literal
from urllib.parse import urlsplit

import gradio as gr
import httpx2
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field

API_URL = os.environ.get("ATLAS_API_URL", "http://localhost:8000")   # http://api:8000 in compose

class AgentEvent(BaseModel):                # compact copy of Day 77's frozen envelope
    seq: int = 0
    type: Literal["status", "token", "tool_call", "tool_result", "citation", "component",
                  "final", "error", "cancelled", "done"]
    data: dict = Field(default_factory=dict)

def iter_sse(lines: Iterable[str]) -> Iterator[AgentEvent]:
    """SSE lines -> AgentEvents. A blank line ends an event; ':' lines are comments (pings)."""
    event, data, seq = "", [], 0
    for line in lines:
        if not line:
            if event and data:
                yield AgentEvent(seq=seq, type=event, data=json.loads("\n".join(data)))
            event, data = "", []
        elif not line.startswith(":"):
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "event":
                event = value
            elif field == "data":
                data.append(value)
            elif field == "id" and value.isdigit():
                seq = int(value)

# Day 71's markdown policy, the same rule as R4's atlas/safe_output.py: no raw HTML, and no link, image,
# reference definition (`[1]: url`) or bare URL (GitHub autolinks them) off the allow-list; https only,
# exact host, no user@host. One choice is R4's and R5's own: when a form slips past the regexes, Day 71
# withholds the reply, while these show it whole as inert code, so nothing in it can load or link.
ALLOWED_HOSTS: frozenset[str] = frozenset({"docs.orbit.example", "github.com"})
_INLINE = re.compile(r'(!?)\[([^\]\n]*)\]\(\s*((?:[^\s()]|\([^\s()]*\))*)(?:\s+"[^"\n]*")?\s*\)')
# a bare http(s):// or www. URL, which GitHub turns into a link; trailing punctuation stays text
_BARE_URL = re.compile(r"(?:https?://|www\.)[^\s()\[\]<>\"'`]*[^\s()\[\]<>\"'`.,;:!?]", re.I)
_REF_DEF = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s+.*)?$", re.M)
_judge = MarkdownIt("commonmark", {"html": True}).enable("table")
_judge.validateLink = lambda url: True      # the judge sees every URL a lax renderer would

def is_allowed_url(url: str, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> bool:
    """https only, exact hostname match, no user@host tricks. Unparseable means no."""
    try:
        parts = urlsplit(url.strip())
        parts.port                          # raises ValueError on a malformed port
    except ValueError:
        return False
    return parts.scheme == "https" and parts.hostname in allowed_hosts and parts.username is None

def _host(url: str) -> str:                 # the host a browser would fetch: it reads a backslash as "/"
    try:
        return urlsplit(url.replace("\\", "/")).hostname or "unknown host"
    except ValueError:
        return "unknown host"

def _violations(md_text: str, allowed_hosts: frozenset[str]) -> list[str]:
    bad = []
    for block in _judge.parse(md_text):
        bad += [block.content] if block.type == "html_block" else []
        for tok in block.children or []:
            url = tok.attrGet("src") if tok.type == "image" else tok.attrGet("href")
            if tok.type == "html_inline" or (url is not None and not is_allowed_url(url, allowed_hosts)):
                bad.append(url or tok.content)
    return bad

def _fenced(text: str) -> str:
    """A code block no renderer interprets: the fence is longer than any backtick run inside."""
    fence = "`" * max(3, max((len(r) for r in re.findall(r"`+", text)), default=0) + 1)
    return f"{fence}text\n{text}\n{fence}"

def safe_markdown(text: str, *, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    """Model markdown -> markdown with no raw HTML and no off-policy links or images."""
    def fix(m: re.Match) -> str:
        bang, label, url = m.groups()
        if is_allowed_url(url, allowed_hosts):
            return m.group(0)
        return f"[image removed: {_host(url)}]" if bang else label

    def fix_bare(m: re.Match) -> str:
        url = m.group(0)
        if is_allowed_url(url, allowed_hosts):
            return url
        return f"[link removed: {_host(url if '://' in url else 'https://' + url)}]"
    out = _INLINE.sub(fix, text.replace("<", "&lt;"))
    out = _BARE_URL.sub(fix_bare, out)
    out = _REF_DEF.sub(lambda m: m.group(0) if is_allowed_url(m.group(1), allowed_hosts) else "", out)
    return _fenced(text) if _violations(out, allowed_hosts) else out   # fail closed, as inert code

_DOC_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,80}")    # citation ids come from the API: still check

def _step(title: str, body: str) -> gr.ChatMessage:
    return gr.ChatMessage(content=body, metadata={"title": title[:80], "status": "done"})

def to_messages(events: list[AgentEvent]) -> list[gr.ChatMessage]:
    """Fold the event stream into collapsible steps followed by one sanitized answer."""
    steps: list[gr.ChatMessage] = []
    answer, cites, stopped = "", [], ""
    for e in events:
        d = e.data
        if e.type == "status" and "doc_ids" in d:
            steps.append(_step(f"Searched docs: {len(d['doc_ids'])} found", _fenced("\n".join(d["doc_ids"]))))
        elif e.type == "status":
            steps.append(_step(f"Step {d.get('step')}: {d.get('state', 'working')}", ""))
        elif e.type == "tool_call":   # args echo untrusted input: show them as inert code, truncated
            steps.append(_step(f"Tool: {d.get('name')}", _fenced(json.dumps(d.get("args"))[:500])))
        elif e.type == "tool_result" and steps:
            steps[-1].metadata["log"] = f"{d.get('chars', 0):,} chars back"
        elif e.type == "token":
            answer += d.get("text", "")
        elif e.type == "final" and "text" in d:     # investigate sends its answer whole
            answer = d["text"]
        elif e.type == "citation" and _DOC_ID.fullmatch(str(d.get("doc_id", ""))):
            cites.append(d["doc_id"])
        elif e.type in ("error", "cancelled"):
            stopped = str(d.get("code", e.type))
    if steps and not (events and events[-1].type in {"done", "error", "cancelled"}):
        steps[-1].metadata["status"] = "pending"    # spinner on the step that is still running
    body = safe_markdown(answer)
    if cites:
        body += "\n\nSources: " + ", ".join(f"`{c}`" for c in cites)
    if stopped:
        body += f"\n\n*Stopped: {stopped}*"
    return steps + ([gr.ChatMessage(content=body)] if body.strip() else [])

def _route(message: str) -> tuple[str, dict]:
    if m := re.fullmatch(r"\s*#(\d+)\s*", message):
        return "/v1/investigate/stream", {"issue_id": int(m.group(1))}
    return "/v1/ask/stream", {"question": message}

def chat_fn(message: str, history: list[dict]) -> Iterator[list[gr.ChatMessage]]:
    path, body = _route(message)            # history is unused: the Day 77 routes are single-turn
    events: list[AgentEvent] = []
    start, ttft = time.monotonic(), None
    try:
        with httpx2.stream("POST", API_URL + path, json=body,
                           timeout=httpx2.Timeout(10.0, read=130.0)) as r:   # > the 120 s agent deadline
            r.raise_for_status()
            for event in iter_sse(r.iter_lines()):
                if ttft is None and event.type in ("token", "final"):
                    ttft = time.monotonic() - start
                events.append(event)
                yield to_messages(events)   # Stop closes this generator, and `with` closes the HTTP stream
    except httpx2.HTTPError as exc:         # API down, 4xx/5xx, or a read timeout
        events.append(AgentEvent(type="error", data={"code": type(exc).__name__}))
    msgs = to_messages(events)
    if ttft is not None and msgs:
        msgs[-1].content += f"\n\n*TTFT {ttft:.1f} s*"
    yield msgs

def build_ui() -> gr.Blocks:
    chatbot = gr.Chatbot(height=560, sanitize_html=True, render_markdown=True)
    return gr.ChatInterface(               # ChatInterface is a gr.Blocks subclass
        fn=chat_fn, chatbot=chatbot, title="Atlas",
        description="Ask about Orbit, or type #209 to investigate an issue.",
        examples=["How do retries back off?", "#209"], cache_examples=False,
    )

if __name__ == "__main__":
    # In compose, set ATLAS_UI_HOST=0.0.0.0 so the container port is reachable (Day 82)
    build_ui().launch(server_name=os.environ.get("ATLAS_UI_HOST", "127.0.0.1"), server_port=7860)
