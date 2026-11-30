# atlas/stubs.py: keyless stand-ins for R2-R4 (Day 77's stubs, now tenant-aware). ATLAS_BACKEND=stub.
# No key, no Postgres. Generation still goes through the ResilientLLM pool it is handed (a
# FakeAsyncClient in stub mode), so breakers, fallbacks and degraded mode behave as in production.
from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

from fastapi import HTTPException

from atlas.api.events import AgentEvent
from atlas.api.models import Answer, Citation
from atlas.jobs import load_open_issues, rules_triage
from atlas.quotas import count_tokens
from atlas.resilience import ResilientLLM
from atlas.services import AskOutcome, AtlasServices
from atlas.tenancy import load_corpus, search
from atlas.ui.components import to_ui_event

WORD = re.compile(r"[a-z0-9_]{3,}")


def _cite_id(doc_id: str) -> str:
    return doc_id.removeprefix("docs/")             # public docs are cited by slug, as in R2


def _best_line(text: str, question: str) -> str:
    """The prose line sharing the most words with the question: a stand-in for a real answer."""
    want = set(WORD.findall(question.lower()))
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and ln.lstrip()[0] not in "-#|`>"]
    return max(lines, key=lambda ln: len(want & set(WORD.findall(ln.lower()))), default="")[:200]

def stub_services() -> AtlasServices:
    corpus, issues = load_corpus(), load_open_issues()   # Day 83's toy tenants, Day 78's open issues

    async def ask(question: str, *, groups: tuple[str, ...], llm: ResilientLLM, effort: str,
                  max_output_tokens: int, prompt_version: str) -> AskOutcome:
        docs = search(corpus, question, groups)          # the tenant filter runs BEFORE ranking
        prompt = "\n\n".join(d.text[:2000] for d in docs) + f"\n\nQuestion: {question}"
        resp, meta = await llm.create(input=prompt, max_output_tokens=max_output_tokens)
        cites = [Citation(doc_id=_cite_id(d.doc_id), quote=_best_line(d.text, question)) for d in docs[:2]]
        text = f"[{resp.model}, prompt {prompt_version}] " + (cites[0].quote if cites else "I don't know.")
        return AskOutcome(Answer(text=text, citations=cites), [_cite_id(d.doc_id) for d in docs], meta,
                          count_tokens(prompt), count_tokens(text))

    async def triage(issue_id: int) -> dict:
        if issue_id not in issues:
            raise HTTPException(404, "not found")
        return rules_triage(issues[issue_id]).model_dump()   # Day 78's rules: proposes, applies nothing

    async def investigate(issue_id: int) -> AsyncIterator[AgentEvent]:
        issue = issues.get(issue_id)
        if issue is None:
            yield AgentEvent(type="error", data={"code": "not_found"})
            return
        words = set(WORD.findall(issue["title"].lower()))
        yield AgentEvent(type="tool_call", data={"name": "search_issues", "args": {"query": issue["title"]}})
        similar = sorted((i for i in issues.values() if i["id"] != issue_id), reverse=True,
                         key=lambda i: len(words & set(WORD.findall(i["title"].lower()))))[:2]
        yield AgentEvent(type="tool_result", data={"name": "search_issues", "chars": len(json.dumps(similar))})
        yield to_ui_event("DuplicateCandidates", json.dumps({"issue_id": issue_id, "candidates": [
            {"issue_id": i["id"], "title": i["title"][:120], "confidence": "low",
             "reason": "shared title words (stub)"} for i in similar]}))     # a Day 80 card
        for d in search(corpus, issue["title"], ("public",))[:2]:
            yield AgentEvent(type="citation", data={"doc_id": _cite_id(d.doc_id)})
        yield AgentEvent(type="final", data={"text": f"Stub diagnosis for #{issue_id}: {issue['title']}",
                                             "usage": {"input_tokens": count_tokens(issue["body"]),
                                                       "output_tokens": 60}})

    return AtlasServices("stub", ask, investigate, triage)
