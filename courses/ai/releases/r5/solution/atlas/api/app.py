# atlas/api/app.py: create_app(settings) wires middleware, routes and the composition root.
# Run: ATLAS_BACKEND=stub ATLAS_REDIS_URL=fake:// uv run uvicorn atlas.api.app:create_app --factory --port 8000
# Install: uv add "fastapi>=0.162" uvicorn "redis>=8.1" fakeredis   Services: Redis (or fake://)
# No `from __future__ import annotations` here: FastAPI must see the Depends() inside closures.
import asyncio
import re
import uuid
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

from atlas.api.auth import Principal, require_principal, require_scope
from atlas.api.deps import Deps, build_deps
from atlas.api.events import sse_stream
from atlas.api.models import AskRequest, InvestigateRequest, TriageRequest
from atlas.api.pipeline import AskResult, Ticket, finish, guard, handle_ask, handle_stream, reserve_stream
from atlas.config import Settings
from atlas.feedback import feedback_router
from atlas.ops import get_overrides
from atlas.quotas import QuotaExceeded
from atlas.tracing import setup_tracing

MAX_BODY_BYTES = 64_000                  # JSON bodies only; AskRequest caps a question at 2,000 chars
_RID = re.compile(r"[A-Za-z0-9-]{8,64}")


class RequestContext:
    """Give every request an id before anything else runs (a caller's valid X-Request-Id is kept)."""
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            sent = dict(scope["headers"]).get(b"x-request-id", b"").decode()
            scope.setdefault("state", {})["request_id"] = sent if _RID.fullmatch(sent) else uuid.uuid4().hex
        await self.app(scope, receive, send)


class BodyLimit:
    """413 for big bodies, 411 when a POST has no Content-Length. Runs before any JSON parsing."""
    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["method"] in ("POST", "PUT", "PATCH"):
            raw = dict(scope["headers"]).get(b"content-length")
            status = 411 if raw is None else 413 if not raw.isdigit() or int(raw) > self.max_bytes else 0
            if status:
                body = {"error": "length_required" if status == 411 else "body_too_large"}
                await JSONResponse(body, status_code=status)(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def on_quota(request: Request, exc: QuotaExceeded) -> JSONResponse:    # Day 83's mapping
    headers = {"Retry-After": str(exc.retry_after_s)} if exc.retry_after_s else {}
    return JSONResponse({"error": exc.code, "retry_after_s": exc.retry_after_s},
                        status_code=413 if exc.code == "input_too_large" else 429, headers=headers)


def admitted(route: str, *, stream: bool = False):
    """Dependency factory: auth, guards and (for streams) the reservation, BEFORE any byte is sent.
    `route` is also the key scope it needs (Day 83: ask, investigate, triage; see auth.SCOPES)."""
    async def dep(request: Request, background: BackgroundTasks,
                  p: Annotated[Principal, Depends(require_scope(route))]) -> Ticket:
        deps: Deps = request.app.state.deps
        raw = (await request.body()).decode()           # cap the raw JSON: covers every body shape
        t = await guard(p, route, raw, deps, request_id=request.state.request_id, background=background)
        if stream:
            await reserve_stream(t, deps)
        return t
    return dep


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()          # ConfigError lists every problem, at boot

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.phoenix_endpoint:
            setup_tracing("atlas", endpoint=settings.phoenix_endpoint)   # Day 42 (endpoint is keyword-only)
        app.state.deps = deps = build_deps(settings)
        app.state.keys = deps.keys                      # Day 83's require_principal reads this
        app.include_router(feedback_router(deps.events, require_principal))   # Day 86 needs the log
        yield
        await deps.redis.aclose()
        if deps.client is not None:
            await deps.client.close()

    app = FastAPI(title="Atlas", version=settings.release, lifespan=lifespan)
    app.add_exception_handler(QuotaExceeded, on_quota)
    app.add_middleware(BodyLimit)                       # added first = innermost
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins),
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
    app.add_middleware(RequestContext)                  # added last = outermost: runs first
    add_routes(app)
    return app


def add_routes(app: FastAPI) -> None:
    @app.post("/v1/ask")
    async def ask(body: AskRequest, request: Request,
                  t: Annotated[Ticket, Depends(admitted("ask"))]) -> AskResult:
        return await handle_ask(t, body, request.app.state.deps)

    @app.post("/v1/ask/stream", response_class=EventSourceResponse)
    async def ask_stream(body: AskRequest, request: Request,
                         t: Annotated[Ticket, Depends(admitted("ask", stream=True))]
                         ) -> AsyncIterable[ServerSentEvent]:
        async for sse in sse_stream(handle_stream(t, body, request.app.state.deps), request, timeout_s=60):
            yield sse

    @app.post("/v1/investigate/stream", response_class=EventSourceResponse)
    async def investigate(body: InvestigateRequest, request: Request,
                          t: Annotated[Ticket, Depends(admitted("investigate", stream=True))]
                          ) -> AsyncIterable[ServerSentEvent]:
        async for sse in sse_stream(handle_stream(t, body, request.app.state.deps), request, timeout_s=120):
            yield sse

    @app.post("/v1/triage")
    async def triage(body: TriageRequest, request: Request,
                     t: Annotated[Ticket, Depends(admitted("triage"))]) -> dict:
        status = 500
        try:
            proposal = await request.app.state.deps.services.triage(body.issue_id)
            status = 200
            return proposal                             # proposes only: a maintainer approves (Day 76)
        except HTTPException as exc:
            status = exc.status_code
            raise
        finally:
            await finish(t, request.app.state.deps, status=status)

    @app.get("/healthz")
    async def healthz(request: Request) -> dict:       # liveness + "what is deployed?" (Day 82)
        return {"status": "ok", "release": request.app.state.deps.settings.release}

    @app.get("/readyz")
    async def readyz(request: Request) -> dict:        # local dependencies only, NEVER the model
        deps: Deps = request.app.state.deps
        ov = get_overrides(deps.ops_redis)
        checks = {"redis": await _redis_ok(deps.redis),
                  "postgres": await asyncio.to_thread(_postgres_ok, deps.settings.database_url),
                  "index": ov.index_version in (None, deps.settings.index_version) and bool(deps.chunks)}
        if not all(checks.values()):
            raise HTTPException(503, detail=checks)
        return {"status": "ready", "backend": deps.services.name, "checks": checks}


async def _redis_ok(redis) -> bool:
    try:
        return bool(await redis.ping())
    except Exception:                                   # readiness reports problems; it never raises
        return False


def _postgres_ok(url: str | None) -> bool:
    if url is None:
        return True                                     # not configured: stub backend or memory index
    try:
        import psycopg
        with psycopg.connect(url, connect_timeout=2) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False
