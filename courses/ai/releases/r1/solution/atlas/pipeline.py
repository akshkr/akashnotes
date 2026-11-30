# atlas/pipeline.py: NEW. Bounded async extraction over issues or docs: progress per record,
# JSONL with provenance, a budget stop, a RunSummary. Env: OPENAI_API_KEY for real runs.
import asyncio
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import openai

from atlas.config import CONCURRENCY, TASK_TIMEOUT_S
from atlas.extract import ExtractResult, aextract_doc, areliable_extract
from atlas.llm import count_sdk_retries, make_aclient, percentile, tracker
from atlas.schemas import load_docs, load_issues


@dataclass
class RunSummary:
    source: str
    n: int
    ok: int
    needs_review: int
    failed: int
    skipped: int
    cost_usd: float
    p50_s: float
    p95_s: float
    per_min: float
    cache_hit_rate: float
    sdk_retries: int
    concurrency: int

    def line(self) -> str:
        return (f"{self.n} {self.source} · ok {self.ok} · review {self.needs_review} · failed {self.failed}"
                f" · skipped {self.skipped} · ${self.cost_usd:.4f} · p50 {self.p50_s:.1f} s"
                f" · p95 {self.p95_s:.1f} s · {self.per_min:.0f}/min · SDK retries {self.sdk_retries}")

    def save(self, path: Path) -> Path:
        path.write_text(json.dumps(asdict(self), indent=1), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> "RunSummary":
        return cls(**json.loads(path.read_text(encoding="utf-8")))

@dataclass
class _Run:
    sem: asyncio.Semaphore
    budget_usd: float
    spent: float = 0.0
    done: int = 0


def over_budget(spent: float, done: int, limit: float) -> bool:
    """Day 18's rule: stop before the call that would cross the limit; guess it costs the average."""
    return spent + (spent / done if done else 0.0) > limit


def to_row(item_id, result: ExtractResult | None, latency_s: float, error: str = "") -> dict:
    if result is None:                         # no result: skipped by the budget, or failed
        return {"id": item_id, "status": "skipped" if error == "budget" else "failed", "attempts": 0,
                "cost_usd": 0.0, "latency_s": round(latency_s, 3), "errors": [error], "record": None}
    return {"id": item_id, "status": "review" if result.needs_review else "ok",
            "attempts": result.attempts, "cost_usd": round(result.cost_usd, 8),
            "latency_s": round(latency_s, 3), **result.provenance, "errors": result.errors,
            "record": result.record.model_dump() if result.record else None}


async def process(item, work, state: _Run, client) -> dict:
    async with state.sem:      # at most `concurrency` records in flight
        if over_budget(state.spent, state.done, state.budget_usd):
            return to_row(item.id, None, 0.0, "budget")
        t0 = time.perf_counter()
        try:
            # one stuck record can't stall the run
            async with asyncio.timeout(TASK_TIMEOUT_S):
                result = await work(item, client=client)
        except (openai.AuthenticationError, openai.NotFoundError):
            raise              # a bad key or model ID fails every record
        except Exception as err:   # anything else fails this record only
            elapsed = time.perf_counter() - t0
            return to_row(item.id, None, elapsed, repr(err)[:200])
        state.spent += result.cost_usd
        state.done += 1
        return to_row(item.id, result, time.perf_counter() - t0)

async def run_pipeline(source: Literal["issues", "docs"], *, concurrency: int = CONCURRENCY,
                       limit: int | None = None, ids: set | None = None, budget_usd: float = 0.50,
                       out_dir: Path = Path("out"), client=None) -> RunSummary:
    items = load_issues() if source == "issues" else load_docs()
    items = [i for i in items if ids is None or i.id in ids][:limit]
    work = areliable_extract if source == "issues" else aextract_doc
    state, ac = _Run(asyncio.Semaphore(concurrency), budget_usd), client or make_aclient()
    out_dir.mkdir(parents=True, exist_ok=True)
    path, rows, t0 = out_dir / f"{source[:-1]}_records.jsonl", [], time.perf_counter()
    with count_sdk_retries() as retries, path.open("w", encoding="utf-8") as f:
        tasks = [asyncio.create_task(process(i, work, state, ac)) for i in items]
        try:
            for n, next_done in enumerate(asyncio.as_completed(tasks), 1):
                row = await next_done          # finish order, not input order: rows carry their id
                rows.append(row)
                f.write(json.dumps(row) + "\n")
                print(f"[{n}/{len(items)}] #{row['id']} {row['status']} {row['attempts']} try "
                      f"${row['cost_usd']:.4f} {row['latency_s']:.1f} s", flush=True)
        finally:
            for t in tasks:
                t.cancel()                     # no-op for finished tasks; stops the rest on an error
            if client is None:
                await ac.close()               # we built it, so we close its connection pool
    lat = [r["latency_s"] for r in rows if r["status"] in ("ok", "review")]
    count = {s: sum(r["status"] == s for r in rows) for s in ("ok", "review", "failed", "skipped")}
    wall = time.perf_counter() - t0
    return RunSummary(source, len(rows), count["ok"], count["review"], count["failed"], count["skipped"],
                      round(sum(r["cost_usd"] for r in rows), 6), percentile(lat, 50), percentile(lat, 95),
                      60 * len(lat) / wall if wall else 0.0, tracker.cache_hit_rate, retries.count,
                      concurrency)
