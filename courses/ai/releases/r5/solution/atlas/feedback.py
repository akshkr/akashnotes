# atlas/feedback.py: Day 86's thumbs tied to a request id, owner-checked, plus policy-controlled content capture.
# Install: uv add fastapi pydantic   Env: ATLAS_LOG_DIR   Services: none
from __future__ import annotations

import json
import time
from typing import Callable, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from atlas.api.auth import Principal
from atlas.monitoring import Answer, EventLog, scrub
from atlas.tenancy import assert_owner                  # Day 83: a foreign id is a 404, like a missing one


class Feedback(BaseModel):
    request_id: str = Field(max_length=64)
    rating: Literal["up", "down"]
    reason: Literal["wrong", "unhelpful", "unsafe", "other"] | None = None
    comment: str | None = Field(default=None, max_length=1000)


def feedback_router(log: EventLog, current: Callable[..., Principal]) -> APIRouter:
    log.write("CREATE TABLE IF NOT EXISTS feedback (request_id, ts, rating, reason, comment)")
    log.write("CREATE TABLE IF NOT EXISTS content (request_id PRIMARY KEY, user_id, question, answer, citations)")
    router = APIRouter()

    @router.post("/v1/feedback", status_code=204)
    def give_feedback(fb: Feedback, p: Principal = Depends(current)) -> None:
        event = log.get(fb.request_id)
        if event is None:
            raise HTTPException(404, "not found")
        assert_owner(p, event.tenant_id)
        comment = scrub(fb.comment) if fb.comment else None          # scrub on write (Day 73)
        log.write("INSERT INTO feedback VALUES (?, ?, ?, ?, ?)",
                  (fb.request_id, time.time(), fb.rating, fb.reason, comment))
        log.add_score(fb.request_id, "thumbs", fb.rating == "up", "user")

    return router

def store_content(log: EventLog, request_id: str, user_id: str, question: str, answer: Answer,
                  capture: bool = True) -> None:
    """Keep question/answer text only where policy allows (Day 73), scrubbed before it's stored."""
    if capture:
        log.write("INSERT OR REPLACE INTO content VALUES (?, ?, ?, ?, ?)",
                  (request_id, user_id, scrub(question), scrub(answer.text), json.dumps(answer.citations)))


def content_for(log: EventLog, request_id: str) -> dict | None:
    row = log.db.execute("SELECT c.*, e.tenant_id, e.ts FROM content c JOIN events e USING (request_id) "
                         "WHERE c.request_id = ?", (request_id,)).fetchone()
    keys = ["request_id", "user_id", "question", "answer", "citations", "tenant_id", "ts"]
    return dict(zip(keys, row)) if row else None
