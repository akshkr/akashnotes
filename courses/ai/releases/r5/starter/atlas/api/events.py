# atlas/api/events.py: Day 77's request/response models, the AgentEvent envelope and sse_stream().
# atlas/api/models.py re-exports the models. No key needed.
import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Literal

import anyio
from fastapi import Request
from fastapi.sse import ServerSentEvent
from pydantic import BaseModel, Field

class Citation(BaseModel):                  # compact copy of Day 15
    doc_id: str
    quote: str

class Answer(BaseModel):                    # the API's answer: the kept claims' sentences + their citations
    text: str
    citations: list[Citation]

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)   # caps prompt size (and cost) at the door
    top_k: int = Field(default=5, ge=1, le=10)

class AskResponse(BaseModel):
    answer: Answer
    usage: dict
    request_id: str

class InvestigateRequest(BaseModel):
    issue_id: int = Field(ge=1)

class TriageRequest(BaseModel):
    issue_id: int = Field(ge=1)

class TriageDraft(BaseModel):               # what the model fills in (strict schema: all required)
    labels: list[str]
    duplicate_of: int | None
    needs_human: bool
    reply_draft: str

class TriageProposal(TriageDraft):
    issue_id: int
    requires_approval: bool = True          # set by code, never by the model (Day 55, Day 76)

EventType = Literal["status", "token", "tool_call", "tool_result", "citation", "component",
                    "final", "error", "cancelled", "done"]

class AgentEvent(BaseModel):
    seq: int = 0                    # stamped by sse_stream, so producers never track it
    type: EventType
    data: dict = Field(default_factory=dict)

def to_sse(e: AgentEvent) -> ServerSentEvent:
    # data= JSON-encodes, so every event (tokens too) parses the same way on the client
    return ServerSentEvent(id=str(e.seq), event=e.type, data=e.data)

log = logging.getLogger("atlas.api")

async def sse_stream(events: AsyncGenerator[AgentEvent, None], request: Request, *,
                     timeout_s: float = 60) -> AsyncIterator[ServerSentEvent]:
    """Stamp seq ids; stop on disconnect or deadline; always close upstream; end with `done`."""
    deadline, seq = asyncio.get_running_loop().time() + timeout_s, 0

    def stamp(e: AgentEvent) -> ServerSentEvent:
        nonlocal seq
        seq += 1
        return to_sse(e.model_copy(update={"seq": seq}))

    try:
        while True:
            try:
                async with asyncio.timeout_at(deadline):    # wraps the wait, never a yield
                    event = await anext(events)
            except StopAsyncIteration:
                break
            except TimeoutError:
                yield stamp(AgentEvent(type="error", data={"code": "timeout", "after_s": timeout_s}))
                break
            if await request.is_disconnected():
                log.info("client gone, stopped after %d events", seq)
                return                                      # no `done`: nobody is listening
            yield stamp(event)
    except Exception:
        log.exception("stream failed")                      # full trace in logs, not on the wire
        yield stamp(AgentEvent(type="error", data={"code": "internal"}))
    finally:
        with anyio.CancelScope(shield=True):                # cleanup must finish even when cancelled
            await events.aclose()
    yield stamp(AgentEvent(type="done"))
