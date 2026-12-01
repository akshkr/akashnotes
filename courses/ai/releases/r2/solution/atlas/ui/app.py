# atlas/ui/app.py: NEW. A Gradio chat over the PUBLIC snapshot, behind a spend guard.
# Install: gradio (in pyproject); the default reranker needs `uv sync --extra cross-encoder`
# Env: OPENAI_API_KEY, ATLAS_SNAPSHOT (default snapshots/public),
#   ATLAS_SHARE=1 for a temporary public link, ATLAS_DEMO_BUDGET_USD (default 1.00)
# Run from the project root: uv run python -m atlas.ui.app
import os
import threading
import time
from collections import deque

import gradio as gr

from atlas.config import SNAPSHOT_DIR
from atlas.llm import tracker
from atlas.rag import IDK_TEXT, SearchIndex, ask, make_index

MAX_CHARS, PER_MINUTE = 500, 10
BUDGET_USD = float(os.environ.get("ATLAS_DEMO_BUDGET_USD", "1.00"))
_recent: deque[float] = deque()
_lock = threading.Lock()
INDEX: SearchIndex | None = None


def guard(message: str) -> str | None:
    """Refuse before any model call. Returns the refusal text, or None to go ahead."""
    if not message.strip() or len(message) > MAX_CHARS:
        return f"Please ask a question about Orbit in under {MAX_CHARS} characters."
    if tracker.total_usd >= BUDGET_USD:
        return "This demo has used its budget for now. Please try again later."
    with _lock:                                     # one sliding window for the whole process
        now = time.monotonic()
        while _recent and now - _recent[0] > 60:
            _recent.popleft()
        if len(_recent) >= PER_MINUTE:
            return "The demo is busy. Please try again in a minute."
        _recent.append(now)
    return None


def flatten(history: list[dict]) -> list[dict]:
    """Gradio 6 sends content as a list of parts; ask() wants plain strings. Last 3 Q/A pairs."""
    turns = []
    for m in history[-6:]:
        c = m["content"]
        text = c if isinstance(c, str) else "".join(p.get("text", "") for p in c if p.get("type") == "text")
        turns += [{"role": m["role"], "content": text}] if text else []
    return turns


def respond(message: str, history: list[dict]) -> str:
    """The chat callback: guard, ask() over the public index, then Markdown.
    ask() returns only the claims that checked out: show each kept sentence
    with its source's number, then the numbered sources. With no claims
    left, the reply is IDK_TEXT, with no sources."""
    refusal = guard(message)
    if refusal:
        return refusal                      # refused before any model call: $0
    answer = ask(message, index=INDEX, groups=("public",),
                 history=flatten(history))
    if not answer.claims:                   # every claim struck, or none made
        return IDK_TEXT
    text = " ".join(f"{c.sentence} [{i}]"
                    for i, c in enumerate(answer.claims, 1))
    sources = "\n".join(f'{i}. `{c.doc_id}`: "{c.quote}"'
                        for i, c in enumerate(answer.claims, 1))
    return f"{text}\n\n**Sources**\n{sources}"


def main(**chat_kwargs) -> None:
    global INDEX
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set: the demo needs it to answer.")
    INDEX = make_index("memory", snapshot=SNAPSHOT_DIR)    # public-only: issue chunks can't reach the page
    demo = gr.ChatInterface(fn=respond, title="Atlas: ask the Orbit docs",
                            description="Answers come only from Orbit's public docs, with sources.", **chat_kwargs)
    demo.launch(share=os.environ.get("ATLAS_SHARE") == "1")


if __name__ == "__main__":
    main()
