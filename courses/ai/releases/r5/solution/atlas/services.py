# atlas/services.py: the seam between the API and R2-R4 (replaces Day 77's AtlasServices).
# ATLAS_BACKEND=stub -> atlas/stubs.py; reference -> thin adapters over the r4-reference modules.
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import pydantic

from atlas.api.events import AgentEvent
from atlas.api.models import Answer
from atlas.config import Settings
from atlas.resilience import CallMeta


@dataclass
class AskOutcome:
    answer: Answer
    hits: list[str]              # retrieved doc ids: online checks compare citations with them
    meta: CallMeta               # which model answered, attempts, fallback (Day 84)
    input_tokens: int            # real usage from the response, not a length heuristic
    output_tokens: int


@dataclass(frozen=True)
class AtlasServices:
    """Day 77's seam, widened: ask() gets the tenant's groups, a model pool and a prompt version."""
    name: str                                        # "reference" | "stub", shown by /readyz
    ask: Callable[..., Awaitable[AskOutcome]]        # (question, *, groups, llm, effort, ...)
    investigate: Callable[[int], AsyncIterator[AgentEvent]]
    triage: Callable[[int], Awaitable[dict]]


def load_services(settings: Settings) -> AtlasServices:
    if settings.backend == "stub":
        from atlas.stubs import stub_services
        return stub_services()
    try:
        return reference_services(settings)
    except ImportError as exc:                       # fail at startup, never on a customer's request
        raise RuntimeError(f"ATLAS_BACKEND=reference needs the r4-reference modules ({exc}); "
                           "check out the tag, or set ATLAS_BACKEND=stub") from exc

async def adapt_graph_events(updates: AsyncIterator[Any]) -> AsyncIterator[AgentEvent]:
    """LangGraph stream_mode="updates" chunks, {node: state_update}, -> Day 77 AgentEvents."""
    usage: dict = {}
    async for chunk in updates:
        for node, update in chunk.items():
            if not isinstance(update, dict):          # "__interrupt__" carries a tuple
                continue
            usage = update.get("usage", usage)
            for m in update.get("messages", []):
                for call in getattr(m, "tool_calls", None) or []:
                    yield AgentEvent(type="tool_call", data={"name": call["name"], "args": call["args"]})
                if getattr(m, "type", "") == "tool":
                    yield AgentEvent(type="tool_result", data={"name": m.name, "chars": len(str(m.content))})
            if d := update.get("diagnosis"):          # R3's Diagnosis, as a dict
                for c in d.get("doc_citations", []):
                    yield AgentEvent(type="citation", data={"doc_id": c["doc_id"]})
                yield AgentEvent(type="final", data={"text": f"{d['summary']}\n\nProbable cause: "
                                                     f"{d['probable_cause']}", "usage": usage,
                                                     "needs_human": d["needs_human"]})
            else:
                yield AgentEvent(type="status", data={"step": node, "state": "done"})


class ParseShim:
    """ResilientLLM calls client.responses.create(); route it to .parse() so R2's schema is kept."""

    def __init__(self, client: Any) -> None:
        self._client, self.responses = client, self

    async def create(self, **kwargs: Any) -> Any:
        return await self._client.responses.parse(**kwargs)

def reference_services(settings: Settings) -> AtlasServices:
    """Adapters over R2 (Day 34), R3 (Day 61) and R4 (Day 76). Any missing module raises ImportError."""
    from langgraph.checkpoint.sqlite import SqliteSaver

    from atlas import rag
    from atlas.config import STATE_DIR                  # R4's constant, kept in config.py
    from atlas.graph import AgentConfig, build_investigator_graph
    from atlas.prompts.registry import load_prompt      # Day 21: returns a Prompt, so use .text; release.toml picks the version
    from atlas.schemas import Answer as R2Answer
    from atlas.tools import read_issue
    from atlas.triage import build_triage_graph

    index = rag.make_index()                            # ATLAS_INDEX=pg|memory, as in R2

    async def ask(question: str, *, groups: tuple[str, ...], llm: Any, effort: str,
                  max_output_tokens: int, prompt_version: str) -> AskOutcome:
        hits = await asyncio.to_thread(rag.retrieve, question, index=index, groups=groups)
        context, used = rag.build_context(hits)
        try:
            resp, meta = await llm.create(instructions=load_prompt("ask", prompt_version).text,
                                          input=f"{context}\n\nQuestion: {question}", text_format=R2Answer,
                                          reasoning={"effort": effort}, max_output_tokens=max_output_tokens,
                                          store=False)    # Day 73: the provider keeps nothing
        except pydantic.ValidationError:                # JSON cut off at the output cap (Day 16)
            idk = Answer(text=rag.IDK_TEXT, citations=[])
            return AskOutcome(idk, [], CallMeta(llm.models[0], 1, False, False, 0.0), 0, max_output_tokens)
        draft = resp.output_parsed or R2Answer(claims=[])
        kept, _struck = rag.check_claims(draft.claims, used)   # Day 28: claim by claim
        answer = Answer.model_validate({"text": rag.answer_text(R2Answer(claims=kept)),
                                        "citations": [{"doc_id": c.doc_id, "quote": c.quote}
                                                      for c in kept]})
        u = resp.usage
        return AskOutcome(answer, [h.chunk.doc_id for h in used], meta,
                          u.input_tokens if u else 0, u.output_tokens if u else 0)

    async def investigate(issue_id: int) -> AsyncIterator[AgentEvent]:
        cfg = AgentConfig()
        graph = build_investigator_graph(config=cfg)    # no checkpointer: a one-shot API run
        start = {"thread_id": f"api-{issue_id}", "issue": read_issue(issue_id).model_dump()}
        updates = graph.astream(start, {"recursion_limit": 4 * cfg.max_steps + 12}, stream_mode="updates")
        async for event in adapt_graph_events(updates):
            yield event

    def triage_sync(issue_id: int) -> dict:
        saver = SqliteSaver(sqlite3.connect(str(STATE_DIR / "triage.sqlite"), check_same_thread=False))
        graph = build_triage_graph(saver)               # same file and thread id as R4's cli.py
        cfg = {"configurable": {"thread_id": f"triage-{issue_id}"}, "recursion_limit": 30}
        if done := graph.get_state(cfg).values.get("proposal"):
            return done                                 # already proposed: same answer, $0
        return graph.invoke({"issue_id": issue_id}, cfg)["proposal"]   # pauses at approval

    async def triage(issue_id: int) -> dict:
        return await asyncio.to_thread(triage_sync, issue_id)

    return AtlasServices("reference", ask, investigate, triage)
