# atlas/llm.py: Day 12's client and cost math, plus the chat model the graph runs on (Day 53).
# Install: uv add "openai>=3.46,<4" "langchain-openai==1.7.4" langchain-core
# Env: OPENAI_API_KEY (unset = keyless ScriptedChatModel), ATLAS_MODEL. Importing never calls the API.
from __future__ import annotations

import json
import os
import sys
from functools import cache

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from openai import OpenAI

from atlas.config import MODEL, PRICES


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    p_in, p_out = PRICES[model]  # a KeyError beats a silent $0; cache discounts ignored
    return (input_tokens * p_in + output_tokens * p_out) / 1_000_000


@cache
def get_client() -> OpenAI:  # one client per process (Day 12); only web_search uses it directly
    return OpenAI(max_retries=2, timeout=30)


def make_chat_model(model: str = MODEL):
    """ChatOpenAI on the Responses API, or the scripted stand-in when there is no key."""
    if not os.environ.get("OPENAI_API_KEY"):
        print("llm: no OPENAI_API_KEY, using ScriptedChatModel (offline, $0)", file=sys.stderr)
        return ScriptedChatModel()
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=model, use_responses_api=True, max_retries=2)  # always pass model=


def _data(messages: list, tool: str) -> object:
    """The data of the latest successful result from `tool`, or None."""
    for m in reversed(messages):
        if m.type == "tool" and m.name == tool and m.text.startswith("{"):
            env = json.loads(m.text)
            return env.get("data") if env.get("ok") else None
    return None


def _scripted_draft(messages: list, issue_id: int, mode: str) -> dict:
    page = _data(messages, "get_doc_section") or {"doc_id": "faq", "text": ""}
    lines = [ln.strip() for ln in page["text"].splitlines()
             if len(ln.strip()) > 30 and not ln.startswith(("#", "|", "```", ">"))]
    quote = lines[0][:90] if lines else ""
    similar = [r["id"] for r in (_data(messages, "search_issues") or []) if r["id"] != issue_id][:2]
    return {"summary": f"Scripted diagnosis for #{issue_id}.", "probable_cause": "See the cited doc.",
            "next_steps": ["Read the cited section and confirm the reporter's version."],
            "doc_citations": [{"doc_id": "made-up-page" if mode == "bad_cite" else page["doc_id"],
                               "quote": quote}] if quote else [],
            "similar_issue_ids": similar, "needs_human": not quote}


class ScriptedChatModel(BaseChatModel):
    """Keyless stand-in (built on Day 53): search issues, search docs, read one page, submit."""
    mode: str = "investigate"  # "investigate" | "bad_cite" | "loop"

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        return self  # the script already knows the tool names

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        n = sum(m.type == "ai" for m in messages)          # earlier turns decide the next one
        task = next(m.text for m in messages if m.type == "human")
        issue_id = int(task.split("#", 1)[1].split(" ", 1)[0])
        title = task.splitlines()[0].split(": ", 1)[-1]
        if self.mode == "loop" or n == 0:
            name, args = "search_issues", {"query": title}
        elif n == 1:
            name, args = "search_docs", {"query": title, "k": 3}
        elif n == 2:
            hits = _data(messages, "search_docs") or [{"doc_id": "faq"}]
            name, args = "get_doc_section", {"doc_id": hits[0]["doc_id"], "heading": None}
        else:
            name, args = "submit_diagnosis", _scripted_draft(messages, issue_id, self.mode)
        n_in = sum(len(m.text) for m in messages) // 4      # about 4 characters per token
        reply = AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{n}",
                                                   "type": "tool_call"}],
                          usage_metadata={"input_tokens": n_in, "output_tokens": 60,
                                          "total_tokens": n_in + 60})
        return ChatResult(generations=[ChatGeneration(message=reply)])
