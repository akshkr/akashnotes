# atlas/model_router.py: Day 85's router: cheapest adequate model first, escalate once when a check fails.
# R5's ask path (atlas/api/pipeline.py) calls answer_routed(); a cached answer skips it.
# Install: uv add numpy pydantic   Env: ATLAS_MODEL, ATLAS_STRONG_MODEL, ORBIT_DATA
from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass, field
from pathlib import Path

from atlas.cache import Answer, Citation, key_terms

CHEAP = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
STRONG = os.environ.get("ATLAS_STRONG_MODEL", "gpt-6.1-terra")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
# USD per 1M tokens: (input, cached input, output). As of 2026-11; verify at the pricing page.
PRICES = {"gpt-6-luna": (0.10, 0.01, 0.50), "gpt-6.1-terra": (1.00, 0.05, 5.00)}
HARD = re.compile(r"\b(why|investigate|debug|root cause|compare|migrat\w*|upgrad\w*|in what order)\b", re.I)


@dataclass(frozen=True)
class RouteDecision:
    model: str
    effort: str           # reasoning effort (Day 6): a second, finer cost knob
    reason: str


def choose_model(question: str, *, plan: str = "free") -> RouteDecision:
    if plan == "demo":                              # public demo tenant: cheap only
        return RouteDecision(CHEAP, "low", "demo plan")
    if len(question) > 1_500 or HARD.search(question) or question.count("?") > 1:
        return RouteDecision(STRONG, "medium", "investigation / multi-part")
    if key_terms(question):
        return RouteDecision(CHEAP, "low", "exact-term lookup")
    return RouteDecision(CHEAP, "medium", "default")

KNOWN_DOCS = {p.stem for p in (DATA_DIR / "docs").glob("*.md")}
UNSURE = re.compile(r"\b(i don't know|not sure|cannot find|no information)\b", re.I)


def needs_escalation(answer: Answer, known: Collection[str] | None = None) -> str | None:
    """Day 85's code check (Day 44-style). Returns a reason to escalate, or None if the answer may ship
    and may be cached. `known`: the doc ids it may cite, the retrieved ones when the caller has them
    (that covers tenant runbooks); by default, Orbit's public docs."""
    if UNSURE.search(answer.text):
        return "model unsure"
    if not answer.citations:
        return "no citation"
    known = KNOWN_DOCS if known is None else known
    unknown = [c.doc_id for c in answer.citations if c.doc_id not in known]
    return f"cites unknown doc {unknown[0]!r}" if unknown else None


@dataclass
class CallResult:
    answer: Answer
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0
    seconds: float = 0.0
    model: str | None = None         # the model that really answered (a Day 84 fallback); None = the routed one
    hits: list[str] | None = None    # retrieved doc ids; when given, a cited doc must be one of them


ModelCall = Callable[[str, RouteDecision], Awaitable[CallResult]]     # plug in any provider


def cost_usd(model: str, input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> float:
    if model not in PRICES:
        raise KeyError(f"no price for {model!r}: add it to PRICES from the pricing page")
    p_in, p_cached, p_out = PRICES[model]
    return ((input_tokens - cached_tokens) * p_in + cached_tokens * p_cached + output_tokens * p_out) / 1e6

@dataclass
class RouteTrace:
    decisions: list[RouteDecision] = field(default_factory=list)
    results: list[CallResult] = field(default_factory=list)
    escalated: bool = False
    cost_usd: float = 0.0
    latency_s: float = 0.0


async def run_once(call: ModelCall, question: str, d: RouteDecision, trace: RouteTrace) -> CallResult:
    r = await call(question, d)
    trace.decisions.append(d)
    trace.results.append(r)
    trace.cost_usd += cost_usd(r.model or d.model, r.input_tokens, r.output_tokens, r.cached_tokens)
    trace.latency_s += r.seconds                    # escalation is sequential: the user waits for both
    return r


async def answer_routed(question: str, *, plan: str = "free", call: ModelCall,
                        first: RouteDecision | None = None) -> tuple[Answer, RouteTrace]:
    """Route, call, check; on a failed check, call the strong model once. `first` overrides the route
    (Day 88's forced fallback). No escalation on the demo plan, or when the strong model already answered."""
    trace = RouteTrace()
    first = first or choose_model(question, plan=plan)
    r = await run_once(call, question, first, trace)
    reason = needs_escalation(r.answer, r.hits)
    if reason and (r.model or first.model) != STRONG and plan != "demo":
        trace.escalated = True
        r = await run_once(call, question, RouteDecision(STRONG, "medium", f"escalated: {reason}"), trace)
    return r.answer, trace

class SimulatedModels:
    """Offline ModelCall with canned behaviour (NOT real model quality). The cheap model
    fails multi-doc questions about half the time; the strong model rarely fails."""

    def __init__(self, gold: dict[str, list[str]]) -> None:
        self.gold = gold                            # question -> cited doc ids from qa_gold

    async def __call__(self, question: str, d: RouteDecision) -> CallResult:
        docs = self.gold.get(question, ["faq"])
        roll = int(hashlib.sha256(f"{d.model}|{question}".encode()).hexdigest(), 16) % 100
        unsure = (55 if len(docs) > 1 else 15) if d.model == CHEAP else 4
        if roll < unsure:
            answer = Answer(text="I don't know.")
        elif roll < unsure + 8:                     # confidently wrong: real doc, wrong one
            answer = Answer(text="(simulated)", citations=[Citation(doc_id="glossary", quote="...")])
        else:
            answer = Answer(text="(simulated)", citations=[Citation(doc_id=docs[0], quote="...")])
        out = 250 if d.effort == "low" else 450     # reasoning tokens bill as output
        secs = (0.8 if d.model == CHEAP else 2.2) + out / 300
        return CallResult(answer, input_tokens=2_400, output_tokens=out, cached_tokens=1_100, seconds=secs)
