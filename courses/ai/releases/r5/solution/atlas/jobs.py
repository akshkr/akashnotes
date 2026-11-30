# atlas/jobs.py: queue-side helpers for long Atlas work (Day 78).
# Install: uv add "rq>=3.0,<4" "redis>=8.1" pydantic      (no Docker: uv add fakeredis)
# Env: ATLAS_REDIS_URL (default redis://localhost:6379/0; "fake://" = in-process fakeredis),
#      ORBIT_DATA (default datasets/orbit), ATLAS_TRIAGE ("rules" default, or "llm")
# Services: Redis 8 (compose.yaml). Worker: rq worker atlas-reports --with-scheduler
from __future__ import annotations
import json
import os
import uuid
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from redis import Redis
from rq import Queue, Retry, get_current_job
from rq.job import Job

REDIS_URL = os.environ.get("ATLAS_REDIS_URL", "redis://localhost:6379/0")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
QUEUE_NAME = "atlas-reports"
DAY = 86_400                                  # seconds: idempotency keys and results live a day


@lru_cache(maxsize=1)
def _fake_server():
    import fakeredis
    return fakeredis.FakeServer()             # one shared in-process "server" for all clients


@lru_cache(maxsize=4)
def get_redis(url: str = REDIS_URL, *, decode: bool = True) -> Redis:
    """decode=True for our str keys; RQ needs decode=False because it stores pickled bytes."""
    if url.startswith("fake://"):
        import fakeredis
        return fakeredis.FakeRedis(server=_fake_server(), decode_responses=decode)
    return Redis.from_url(url, decode_responses=decode)


def get_queue(*, inline: bool = False) -> Queue:
    # inline=True runs each job inside enqueue(): no worker needed. For tests and demos only.
    return Queue(QUEUE_NAME, connection=get_redis(decode=False), is_async=not inline)

class TriageProposal(BaseModel):
    """Compact copy of Day 76's output shape. Atlas *proposes*; a human approves (Day 55)."""
    issue_id: int
    labels: list[str]
    duplicate_of: int | None
    needs_human: bool
    reason: str


def load_open_issues() -> dict[int, dict]:
    path = DATA_DIR / "issues" / "issues.jsonl"
    rows = (json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return {r["id"]: r for r in rows if r["state"] == "open"}


def rules_triage(issue: dict) -> TriageProposal:
    """Keyless stand-in for R4's triage step: free and deterministic, so plumbing tests are cheap."""
    text = f"{issue['title']} {issue['body']}".lower()
    urgent = any(w in text for w in ("crash", "data loss", "memory", "security", "deadlock"))
    return TriageProposal(issue_id=issue["id"], duplicate_of=None, needs_human=urgent,
                          labels=[l for l in issue["labels"] if l.startswith(("type:", "comp:"))],
                          reason="keyword rules (no model call)")


def triage_issue(issue: dict) -> TriageProposal:
    if os.environ.get("ATLAS_TRIAGE", "rules") == "llm":
        from llm_jobs import llm_triage       # sibling module; imported only when you opt in
        return llm_triage(issue)
    return rules_triage(issue)

def report_keys(job_key: str) -> tuple[str, str]:
    return f"report:{job_key}:done", f"report:{job_key}:results"


def build_triage_report(job_key: str, issue_ids: list[int],
                        triage: Callable[[dict], TriageProposal] | None = None) -> dict:
    """The RQ job. Resumable: finished items are recorded in Redis and skipped on a re-run."""
    triage = triage or triage_issue
    r, issues, job = get_redis(), load_open_issues(), get_current_job()
    done_key, results_key = report_keys(job_key)
    skipped = processed = 0
    for n, issue_id in enumerate(issue_ids, start=1):
        if r.sismember(done_key, issue_id):
            skipped += 1
        else:
            proposal = triage(issues[issue_id])           # the slow, billed part
            pipe = r.pipeline()                           # MULTI/EXEC: both writes or neither
            pipe.hset(results_key, str(issue_id), proposal.model_dump_json())
            pipe.sadd(done_key, issue_id)
            pipe.expire(results_key, DAY).expire(done_key, DAY)
            pipe.execute()
            processed += 1
        if job is not None:                               # None when called outside a worker
            job.meta.update(done=n, total=len(issue_ids))
            job.save_meta()
    proposals = [json.loads(v) for v in r.hgetall(results_key).values()]
    return {"job_key": job_key, "skipped": skipped, "processed": processed,
            "total": len(proposals),
            "needs_human": sorted(p["issue_id"] for p in proposals if p["needs_human"])}

class JobInfo(BaseModel):
    """What clients see. Named JobInfo so it doesn't shadow RQ's JobStatus enum."""
    job_id: str
    state: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    progress: float
    result: dict | None = None
    error: str | None = None


_STATE = {"created": "queued", "queued": "queued", "deferred": "queued", "scheduled": "queued",
          "rate_limited": "queued", "ready_to_enqueue": "queued", "started": "running",
          "finished": "succeeded", "failed": "failed", "stopped": "cancelled",
          "canceled": "cancelled"}


def enqueue_report(issue_ids: list[int], *, idempotency_key: str, inline: bool = False) -> str:
    r, job_id = get_redis(), f"report-{uuid.uuid4().hex[:12]}"
    # SET NX is the gate: only the first request with this key wins. Check-then-enqueue would race.
    if not r.set(f"idem:{idempotency_key}", job_id, nx=True, ex=DAY):
        return r.get(f"idem:{idempotency_key}")       # same key -> same job, no second bill
    get_queue(inline=inline).enqueue(
        build_triage_report, job_id, issue_ids, job_id=job_id, job_timeout=1800,
        result_ttl=DAY, failure_ttl=7 * DAY, retry=Retry(max=3, interval=[10, 30, 60]))
    return job_id


def job_info(job_id: str) -> JobInfo:
    """Raises rq.exceptions.NoSuchJobError for unknown or expired ids (the API returns 404)."""
    job = Job.fetch(job_id, connection=get_redis(decode=False))
    state = _STATE[job.get_status().value]
    done, total = job.meta.get("done", 0), job.meta.get("total", 0)
    error = job.exc_info.strip().splitlines()[-1] if state == "failed" and job.exc_info else None
    return JobInfo(job_id=job_id, state=state, error=error,
                   progress=1.0 if state == "succeeded" else round(done / total, 3) if total else 0.0,
                   result=job.return_value() if state == "succeeded" else None)
