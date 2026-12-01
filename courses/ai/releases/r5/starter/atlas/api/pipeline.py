# atlas/api/pipeline.py: ONE request path for every route, in a fixed order: kill switches, input cap,
# rate limit, tenant-scoped cache, token reservation, model route, resilient call, then settle + event row.
# No key needed with ATLAS_BACKEND=stub. Every stage reuses the day that built it.
from __future__ import annotations

import asyncio
import dataclasses
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import anyio
from fastapi import BackgroundTasks, HTTPException

from atlas.api.auth import Principal
from atlas.api.deps import Deps
from atlas.api.events import AgentEvent
from atlas.api.models import AskRequest, AskResponse, InvestigateRequest
from atlas.cache import cache_scope, detect_version
from atlas.flags import resolve_prompt
from atlas.model_router import CallResult, RouteDecision, answer_routed, choose_model, cost_usd, needs_escalation
from atlas.monitoring import Answer as CheckedAnswer, RequestEvent, score_request
from atlas.ops import get_overrides, plan_request
from atlas.quotas import PLANS, PlanLimits, QuotaExceeded, Reservation, count_tokens
from atlas.resilience import AllModelsUnavailable, degraded_answer, keyword_search
from atlas.services import AskOutcome
from atlas.tenancy import tenant_key, visible_tenants
from atlas.tracing import step_span

CONTEXT_TOKENS = 1_500              # retrieved sources: Day 83's estimate
INVESTIGATE_TOKENS = 20_000         # flat reservation per agent run, settled to real usage
EFFORTS = ["none", "low", "medium", "high"]


class AskResult(AskResponse):
    """Day 77's response plus the flags that tests, dashboards and the UI read."""
    model: str
    variant: str = "control"
    cached: bool = False
    fallback: bool = False
    degraded: bool = False
    escalated: bool = False                             # Day 85: the cheap answer failed its check

@dataclass
class Ticket:
    """What the guards hand to a handler. `ev` is filled in stage by stage and written once."""
    principal: Principal
    route: str
    limits: PlanLimits
    input_tokens: int
    ev: RequestEvent
    mode: str = "full"                                  # Day 88: "full" | "retrieval_only"
    force_fallback: bool = False
    background: BackgroundTasks | None = None
    reservation: Reservation | None = None
    stream_key: str | None = None
    check: tuple | None = None                          # (CheckedAnswer, hits, question) for Day 86
    started: float = field(default_factory=time.perf_counter)


def hour_key(p: Principal) -> str:                      # feeds Day 88's per-tenant hourly caps
    return tenant_key(p, "tokens_h", time.strftime("%Y%m%d%H", time.gmtime()))


async def guard(p: Principal, route: str, text: str, deps: Deps, *, request_id: str,
                background: BackgroundTasks | None = None) -> Ticket:
    """Stages 4-6: kill switches, input cap, rate limit. Cheapest first; any of them can say no."""
    with step_span("guard", "pipeline", **{"atlas.tenant": p.tenant_id, "atlas.route": route}):
        used = int(await deps.redis.get(hour_key(p)) or 0)
        ov = get_overrides(deps.ops_redis)              # sync, but read at most every 5 s (Day 88)
        plan = plan_request(route, p.tenant_id, ov, tokens_this_hour=used)
        if plan.status == 202:                          # queue mode: R5.0 has no queued ask path
            raise HTTPException(503, plan.message, headers={"Retry-After": "30"})
        if plan.status >= 400:
            raise HTTPException(plan.status, plan.message)
        limits, n_in = PLANS[p.plan], count_tokens(text)
        if n_in > limits.max_input_tokens:
            raise QuotaExceeded("input_too_large")      # 413 before Redis or a model is touched
        rate = await deps.limiter.hit(tenant_key(p, "rpm"), limits.rpm)
        if not rate.allowed:
            raise QuotaExceeded("rate_limited", rate.retry_after_s)   # 429 + Retry-After
    ev = RequestEvent(request_id=request_id, ts=time.time(), tenant_id=p.tenant_id, route=route,
                      model="none", status=200, latency_ms=0.0)
    return Ticket(p, route, limits, n_in, ev, plan.mode, plan.force_fallback, background)

async def reserve_stream(t: Ticket, deps: Deps) -> None:
    """Streams must say no BEFORE the 200 goes out, so they reserve inside the route dependency."""
    out = t.limits.max_output_tokens
    est = INVESTIGATE_TOKENS if t.route == "investigate" else t.input_tokens + CONTEXT_TOKENS + out
    t.reservation = await deps.quotas.reserve(t.principal, est)
    try:
        t.stream_key = await deps.quotas.acquire_stream(t.principal)
    except QuotaExceeded:
        await deps.quotas.settle(t.reservation, 0)      # hand the tokens back
        raise


def bill(ev: RequestEvent, outcomes: list[AskOutcome]) -> None:
    """Every model call this request made, escalations included: real usage x Day 85 prices."""
    ev.input_tokens = sum(o.input_tokens for o in outcomes)
    ev.output_tokens = sum(o.output_tokens for o in outcomes)
    ev.cost_usd = sum(cost_usd(o.meta.model, o.input_tokens, o.output_tokens) for o in outcomes)


async def answer(t: Ticket, question: str, deps: Deps) -> AskResult:
    """Stages 7-10: cache, reserve, route, resilient call. Fills t.ev as it goes."""
    p, ev, out = t.principal, t.ev, t.limits.max_output_tokens
    prompt_v, ev.variant = resolve_prompt("ask", p, deps.release.get(), user_id=p.key_id)   # Day 87
    route = choose_model(question, plan=p.plan)                                              # Day 85
    fallbacks = deps.settings.fallback_models
    if t.force_fallback and fallbacks:                                                      # Day 88 lever
        route = dataclasses.replace(route, model=fallbacks[0], reason="forced fallback")
    model = route.model
    scope = cache_scope(p, model=model, prompt_version=prompt_v, index_version=deps.settings.index_version)
    scope += f":orbit={detect_version(question)}"           # as Day 85's cached_ask() does
    with step_span("cache", "pipeline"):
        hit = await asyncio.to_thread(deps.cache.lookup, scope, question)   # embedding may be a network call
    if hit:
        ev.model, ev.cached, ev.citations = model, True, len(hit.answer.citations)
        return AskResult(answer=hit.answer, usage={}, request_id=ev.request_id, model=model,
                         variant=ev.variant, cached=True)
    if t.reservation is None:                               # JSON routes reserve only on a miss
        t.reservation = await deps.quotas.reserve(p, t.input_tokens + CONTEXT_TOKENS + out)
    outcomes: list[AskOutcome] = []

    async def call(q: str, d: RouteDecision) -> CallResult:   # one model call, as Day 85's router asks
        with step_span("generate", "llm", **{"atlas.model": d.model}):
            o = await deps.services.ask(q, groups=visible_tenants(p), prompt_version=prompt_v,
                                        llm=deps.llms.get(d.model, deps.llms[deps.settings.model]),
                                        effort=min(d.effort, t.limits.effort, key=EFFORTS.index),
                                        max_output_tokens=out)
        outcomes.append(o)
        return CallResult(o.answer, o.input_tokens, o.output_tokens, model=o.meta.model, hits=o.hits)

    try:
        if t.mode == "retrieval_only":                      # Day 88's lever takes the outage path
            raise AllModelsUnavailable([], 0)
        _, trace = await answer_routed(question, plan=p.plan, call=call, first=route)   # Day 85
    except AllModelsUnavailable:                            # Day 84: cited links, no generation
        bill(ev, outcomes)                                  # a cheap call before the outage still cost
        d = degraded_answer(question, keyword_search(question, deps.chunks))
        ev.fallback = ev.degraded = True
        ev.citations = len(d.citations)
        return AskResult(answer=d.model_dump(include={"text", "citations"}), usage={}, model="none",
                         request_id=ev.request_id, variant=ev.variant, fallback=True, degraded=True)

    o = outcomes[-1]                                        # the answer the user gets
    bill(ev, outcomes)
    ev.model, ev.fallback, ev.citations = o.meta.model, o.meta.fallback, len(o.answer.citations)
    t.check = (CheckedAnswer(o.answer.text, [c.doc_id for c in o.answer.citations]), o.hits, question)
    if needs_escalation(o.answer, o.hits) is None and not o.meta.fallback:   # cache only checked answers
        await asyncio.to_thread(deps.cache.store, scope, question, o.answer)
    usage = {"input_tokens": ev.input_tokens, "output_tokens": ev.output_tokens, "cost_usd": ev.cost_usd}
    return AskResult(answer=o.answer, usage=usage, request_id=ev.request_id, model=o.meta.model,
                     variant=ev.variant, fallback=o.meta.fallback, escalated=trace.escalated)


async def finish(t: Ticket, deps: Deps, *, status: int) -> None:
    """Stages 11-12. Always runs (call it from `finally`): settle tokens, then write ONE event row."""
    used = t.ev.input_tokens + t.ev.output_tokens
    with anyio.CancelScope(shield=True):                    # a cancelled request still settles (Day 83)
        if t.reservation:
            await deps.quotas.settle(t.reservation, used)
            await deps.redis.incrby(hour_key(t.principal), used)
            await deps.redis.expire(hour_key(t.principal), 7_200)
        if t.stream_key:
            await deps.quotas.release_stream(t.stream_key)
    t.ev.status, t.ev.latency_ms = status, round((time.perf_counter() - t.started) * 1000, 1)
    deps.events.record(t.ev)                                # metrics only: no question or answer text
    if t.check and t.background is not None and status == 200:
        t.background.add_task(score_request, deps.events, t.ev, *t.check)   # Day 86, after the response


async def handle_ask(t: Ticket, req: AskRequest, deps: Deps) -> AskResult:
    status = 500
    try:
        result = await answer(t, req.question, deps)
        status = 200
        return result
    except HTTPException as exc:
        status = exc.status_code
        raise
    except QuotaExceeded:
        status = 429
        raise
    finally:
        await finish(t, deps, status=status)

async def handle_stream(t: Ticket, req: AskRequest | InvestigateRequest,
                        deps: Deps) -> AsyncIterator[AgentEvent]:
    """Stages 7-12 for SSE routes. Auth, guards and the reservation already ran in the dependency."""
    status = 500
    try:
        if isinstance(req, AskRequest):
            r = await answer(t, req.question, deps)
            if t.check:
                yield AgentEvent(type="status", data={"step": "retrieved", "doc_ids": t.check[1]})
            t.ev.ttft_ms = round((time.perf_counter() - t.started) * 1000, 1)   # Day 90: the TTFT SLI
            yield AgentEvent(type="token", data={"text": r.answer.text})   # one chunk: ResilientLLM doesn't stream
            for c in r.answer.citations:
                yield AgentEvent(type="citation", data={"doc_id": c.doc_id})
            yield AgentEvent(type="final", data=r.model_dump(
                include={"request_id", "model", "cached", "fallback", "degraded"}))
        else:
            async for e in deps.services.investigate(req.issue_id):
                if e.type == "final":                       # the run's real usage, priced like ask
                    u, t.ev.model = e.data.get("usage") or {}, deps.settings.model   # R3 runs on ATLAS_MODEL
                    t.ev.input_tokens, t.ev.output_tokens = u.get("input_tokens", 0), u.get("output_tokens", 0)
                    t.ev.cost_usd = cost_usd(t.ev.model, t.ev.input_tokens, t.ev.output_tokens)
                    e = e.model_copy(update={"data": {**e.data, "request_id": t.ev.request_id}})
                elif e.type == "citation":
                    t.ev.citations += 1
                yield e
        status = 200
    except (GeneratorExit, asyncio.CancelledError):
        status = 499                                        # the client left: not an outage
        raise
    finally:
        await finish(t, deps, status=status)
