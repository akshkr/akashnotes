# tests/test_router.py: Day 85's router. Cheap model first, one escalation when the code check fails, and
# every call billed at the price of the model that really answered. No key, no services.
import asyncio

from atlas.cache import Answer, Citation
from atlas.model_router import CHEAP, STRONG, CallResult, answer_routed, cost_usd, needs_escalation

Q = "How do workers send heartbeats?"                        # no hard words, no exact terms: CHEAP first
CITED = Answer(text="Every heartbeat_seconds.", citations=[Citation(doc_id="leases-and-heartbeats", quote="...")])
IDK = Answer(text="I don't know.")


def models(answers: dict[str, Answer]):
    calls: list[str] = []
    async def call(question: str, d) -> CallResult:
        calls.append(d.model)
        return CallResult(answers[d.model], input_tokens=2_000, output_tokens=300)
    return call, calls


def test_escalates_once_when_the_cheap_answer_fails():
    call, calls = models({CHEAP: IDK, STRONG: CITED})
    answer, trace = asyncio.run(answer_routed(Q, call=call))
    assert answer == CITED and trace.escalated and calls == [CHEAP, STRONG]
    assert trace.decisions[1].reason == "escalated: model unsure"
    assert trace.cost_usd == cost_usd(CHEAP, 2_000, 300) + cost_usd(STRONG, 2_000, 300)


def test_no_escalation_when_the_check_passes_or_on_the_demo_plan():
    call, calls = models({CHEAP: CITED, STRONG: CITED})
    assert not asyncio.run(answer_routed(Q, call=call))[1].escalated and calls == [CHEAP]
    call, calls = models({CHEAP: IDK, STRONG: CITED})
    assert not asyncio.run(answer_routed(Q, plan="demo", call=call))[1].escalated and calls == [CHEAP]


def test_a_fallback_to_the_strong_model_is_not_escalated_again():
    async def call(question: str, d) -> CallResult:          # Day 84's pool already fell back to STRONG
        return CallResult(IDK, input_tokens=2_000, output_tokens=300, model=STRONG)
    _, trace = asyncio.run(answer_routed(Q, call=call))
    assert not trace.escalated and trace.cost_usd == cost_usd(STRONG, 2_000, 300)


def test_retrieved_docs_decide_which_citations_count():
    runbook = Answer(text="Acme uses 900.", citations=[Citation(doc_id="acme/runbook", quote="...")])
    assert needs_escalation(runbook) == "cites unknown doc 'acme/runbook'"   # not a public doc
    assert needs_escalation(runbook, ["acme/runbook"]) is None              # but Acme's search found it
