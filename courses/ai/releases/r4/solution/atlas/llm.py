# atlas/llm.py: R3's cost math and client, plus Day 67's per-agent budget and span (compact).
# Building on your own R3 project? Keep its llm.py and add only the part under "R4 additions".
# Install: uv add "openai>=3.46,<4" opentelemetry-api pydantic · Env: OPENAI_API_KEY (live only)
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cache

from openai import OpenAI
from opentelemetry import trace
from pydantic import BaseModel

from atlas.config import MODEL, PRICES


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:  # R3's signature, unchanged
    p_in, p_out = PRICES[model]  # a KeyError beats a silent $0
    return (input_tokens * p_in + output_tokens * p_out) / 1_000_000


@cache
def get_client() -> OpenAI:  # one client per process, created on the first live call
    return OpenAI(max_retries=2, timeout=30)

# --- R4 additions ---
class BudgetExceeded(Exception):
    """Raised BEFORE a call that would break a per-agent or per-issue $ cap."""


@dataclass
class AgentBudget:  # built on Day 67, without in-flight holds: R4 makes one call at a time
    per_agent_usd: float = 0.02
    total_usd: float = 0.05                     # per issue, so one runaway agent can't drain a batch
    spent: dict[str, float] = field(default_factory=dict)

    @property
    def total(self) -> float:
        return sum(self.spent.values())

    def reserve(self, agent: str, est_usd: float) -> None:
        if self.spent.get(agent, 0.0) + est_usd > self.per_agent_usd:
            raise BudgetExceeded(f"{agent}: per-agent cap ${self.per_agent_usd} reached")
        if self.total + est_usd > self.total_usd:
            raise BudgetExceeded(f"{agent}: per-issue cap ${self.total_usd} reached")

    def add(self, agent: str, usd: float) -> float:
        self.spent[agent] = self.spent.get(agent, 0.0) + usd
        return usd


@contextmanager
def agent_span(name: str, **attrs: object) -> Iterator[trace.Span]:
    """One OTel span per agent call (Day 67). A no-op until Day 42's setup_tracing() runs."""
    tracer = trace.get_tracer("atlas.r4")
    with tracer.start_as_current_span(f"invoke_agent {name}", attributes={
            "gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": name, **attrs}) as span:
        yield span


def call_parsed(agent: str, budget: AgentBudget, *, instructions: str, input: str,
                text_format: type[BaseModel], max_output_tokens: int = 1_500) -> BaseModel:
    """The single door to the model: cap check, span, typed output, no provider storage."""
    p_in, p_out = PRICES[MODEL]
    budget.reserve(agent, (len(instructions + input) / 4 * p_in + max_output_tokens * p_out) / 1e6)
    with agent_span(agent) as span:
        resp = get_client().responses.parse(
            model=MODEL, instructions=instructions, input=input, text_format=text_format,
            reasoning={"effort": "low"}, max_output_tokens=max_output_tokens, store=False)
        usd = budget.add(agent, cost_usd(MODEL, resp.usage.input_tokens, resp.usage.output_tokens))
        span.set_attribute("atlas.cost_usd", usd)
    if resp.output_parsed is None:  # refusal or max_output_tokens: the calling node decides
        raise ValueError(f"{agent}: no parsed output (status={resp.status})")
    return resp.output_parsed


if __name__ == "__main__":
    b = AgentBudget(per_agent_usd=0.001)
    b.add("triager", 0.0009)
    try:
        b.reserve("triager", 0.0002)  # would cross the cap, so it fails before any call
    except BudgetExceeded as e:
        print("BudgetExceeded:", e)
