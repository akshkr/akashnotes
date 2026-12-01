# atlas/monitoring.py: one event per request, scores, metrics, online checks, sampling, alerts.
# Install: uv add pydantic   Env: ATLAS_LOG_DIR (default logs), ORBIT_DATA   Services: none (SQLite)
# Builds on Day 42's latency summary. At scale, the same two tables live in Postgres.
from __future__ import annotations

import functools
import hashlib
import math
import os
import re
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Callable, Literal

LOG_DIR = Path(os.environ.get("ATLAS_LOG_DIR", "logs"))
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
Source = Literal["code", "judge", "user"]


@dataclass(kw_only=True)
class RequestEvent:
    request_id: str
    ts: float
    tenant_id: str
    route: str
    model: str
    variant: str = "control"        # Day 87 sets this during a canary
    status: int
    latency_ms: float
    ttft_ms: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    cached: bool = False            # Day 85 semantic-cache hit
    fallback: bool = False          # Day 84 CallMeta flags
    degraded: bool = False
    citations: int = 0


@dataclass(frozen=True)
class Score:
    request_id: str
    name: str
    passed: bool
    source: Source

COLS = [f.name for f in fields(RequestEvent)]


class EventLog:
    """Append-only SQLite log: one row per request, plus scores that arrive later."""

    def __init__(self, path: Path = LOG_DIR / "atlas_events.db") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=5)
        self.db.execute("PRAGMA journal_mode=WAL")       # readers don't block the writer
        self.db.execute("PRAGMA synchronous=NORMAL")     # safe with WAL, far fewer fsyncs
        self.lock = threading.Lock()                     # one writer at a time
        self.write(f"CREATE TABLE IF NOT EXISTS events ({', '.join(COLS)}, PRIMARY KEY (request_id))")
        self.write("CREATE TABLE IF NOT EXISTS scores (request_id, name, passed, source, ts)")
        self.write("CREATE INDEX IF NOT EXISTS events_ts ON events (ts)")

    def write(self, sql: str, params: tuple | list = ()) -> None:
        with self.lock, self.db:                         # `with db` commits, or rolls back
            self.db.execute(sql, params)

    def record(self, e: RequestEvent) -> None:
        self.write(f"INSERT OR REPLACE INTO events VALUES ({', '.join('?' * len(COLS))})",
                   list(asdict(e).values()))

    def add_score(self, request_id: str, name: str, passed: bool, source: Source) -> None:
        self.write("INSERT INTO scores VALUES (?, ?, ?, ?, ?)",
                   (request_id, name, int(passed), source, time.time()))

    def get(self, request_id: str) -> RequestEvent | None:
        row = self.db.execute("SELECT * FROM events WHERE request_id = ?", (request_id,)).fetchone()
        return RequestEvent(**dict(zip(COLS, row))) if row else None

    def window(self, minutes: int, now: float | None = None, **filters: str) -> list[RequestEvent]:
        """Events in (now - minutes, now], optionally filtered, e.g. tenant_id="acme"."""
        assert set(filters) <= set(COLS), f"unknown filter: {set(filters) - set(COLS)}"
        now = time.time() if now is None else now
        sql = "SELECT * FROM events WHERE ts > ? AND ts <= ?" + "".join(f" AND {k} = ?" for k in filters)
        rows = self.db.execute(sql, [now - minutes * 60, now, *filters.values()])
        return [RequestEvent(**dict(zip(COLS, r))) for r in rows]

    def scores(self, events: list[RequestEvent]) -> list[Score]:
        ids, out = [e.request_id for e in events], []
        for i in range(0, len(ids), 900):                # stay under SQLite's variable limit
            chunk = ids[i:i + 900]
            sql = f"SELECT request_id, name, passed, source FROM scores WHERE request_id IN ({','.join('?' * len(chunk))})"
            out += [Score(r, n, bool(p), s) for r, n, p, s in self.db.execute(sql, chunk)]
        return out

def pct(values: list[float], q: float) -> float:
    """Nearest-rank percentile: q% of values are at or below the result."""
    if not values:
        return math.nan
    s = sorted(values)
    return s[max(0, math.ceil(q / 100 * len(s)) - 1)]


def rate(flags: list[bool]) -> float:
    return sum(flags) / len(flags) if flags else math.nan


def metrics(events: list[RequestEvent], scores: list[Score] = ()) -> dict[str, float]:
    """RED metrics, tokens and dollars, and quality, for one window of events."""
    ok = [e for e in events if e.status < 500]          # 4xx is the caller's problem, not an outage
    lat = [e.latency_ms for e in ok]
    m = {"n": len(events), "error_rate": rate([e.status >= 500 for e in events]),
         "p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95), "mean_ms": sum(lat) / len(lat) if lat else math.nan,
         "ttft_p95_ms": pct([e.ttft_ms for e in ok if e.ttft_ms is not None], 95),
         "usd_total": sum(e.cost_usd for e in events),
         "usd_per_req": sum(e.cost_usd for e in events) / len(events) if events else math.nan,
         "cache_hit": rate([bool(e.cached) for e in ok]), "fallback": rate([bool(e.fallback) for e in ok]),
         "degraded": rate([bool(e.degraded) for e in ok]), "citation_rate": rate([e.citations > 0 for e in ok])}
    code: dict[str, bool] = {}                          # a request passes only if every check passed
    for s in scores:
        if s.source == "code":
            code[s.request_id] = code.get(s.request_id, True) and s.passed
    judge = [s.passed for s in scores if s.source == "judge"]
    thumbs_down = [not s.passed for s in scores if s.source == "user" and s.name == "thumbs"]
    return m | {"n_checked": len(code), "online_pass_rate": rate(list(code.values())),
                "n_judged": len(judge), "judge_pass_rate": rate(judge),
                "n_rated": len(thumbs_down), "thumbs_down_rate": rate(thumbs_down)}

CURRENT_MAJOR = "3"                                   # Orbit 3.2.1 is current
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SECRET = re.compile(r"\b(?:sk|atk)[-_][A-Za-z0-9_-]{12,}")   # OpenAI-style and Atlas (Day 83) keys


@dataclass
class Answer:                                         # compact Day 28 Answer
    text: str
    citations: list[str]


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool


@functools.cache
def corpus_ids() -> frozenset[str]:
    return frozenset(p.stem for p in (DATA_DIR / "docs").glob("*.md"))


def majors(text: str) -> set[str]:
    """Major versions named like "2.x" or "3.2.1" (not "0.5 s", not the "2.x" inside "3.2.x")."""
    return set(re.findall(r"(?<![\d.])([1-9])\.(?:x\b|\d+\.(?:\d+|x\b))", text))


def scrub(text: str) -> str:                          # compact Day 73 regex scrub
    return SECRET.sub("[SECRET]", EMAIL.sub("[EMAIL]", text))


def run_online_checks(event: RequestEvent, answer: Answer, hits: list[str],
                      question: str = "") -> list[CheckResult]:
    """Reference-free: no gold answer needed, so these run on 100% of traffic.
    `event` is there so you can vary checks by route or tenant."""
    return [
        CheckResult("cites_existing_doc", set(answer.citations) <= corpus_ids()),
        CheckResult("cites_retrieved", set(answer.citations) <= set(hits)),
        CheckResult("version_matches", majors(answer.text) <= majors(question) | {CURRENT_MAJOR}),
        CheckResult("answered", "i don't know" not in answer.text.lower()),
        CheckResult("no_pii", scrub(answer.text) == answer.text),
    ]

Judge = Callable[[str, Answer], "bool | None"]


def in_sample(request_id: str, rate: float = 0.1) -> bool:
    """Deterministic: the same request id is in or out on every run, in every process."""
    h = int.from_bytes(hashlib.sha256(request_id.encode()).digest()[:8], "big")
    return h < rate * 2**64


def score_request(log: EventLog, event: RequestEvent, answer: Answer, hits: list[str],
                  question: str = "", judge: Judge | None = None, rate: float = 0.1) -> None:
    """Runs after the response is sent: FastAPI BackgroundTasks here, an RQ worker at scale."""
    for c in run_online_checks(event, answer, hits, question):
        log.add_score(event.request_id, c.name, c.passed, "code")
    if judge is not None and in_sample(event.request_id, rate):
        verdict = judge(question, answer)             # None: the judge refused or broke, so no score
        if verdict is not None:
            log.add_score(event.request_id, "judge_grounded", verdict, "judge")

@dataclass(frozen=True)
class AlertRule:
    name: str
    metric: str
    op: Literal[">", "<"]
    threshold: float                   # absolute, or a multiple of the baseline when baseline_days is set
    window_min: int
    min_samples: int
    severity: Literal["page", "ticket"]
    baseline_days: int | None = None   # compare with the same window N days earlier
    for_min: int = 1                   # fire only if each one-minute check over the last N minutes breached


@dataclass(frozen=True)
class Alert:
    rule: str
    severity: str
    value: float
    limit: float
    n: int
    ts: float


SAMPLES = {"online_pass_rate": "n_checked", "judge_pass_rate": "n_judged", "thumbs_down_rate": "n_rated"}


def window_metrics(log: EventLog, minutes: int, end: float) -> dict[str, float]:
    ev = log.window(minutes, now=end)
    m = metrics(ev, log.scores(ev))
    return m | {"usd_per_hour": m["usd_total"] * 60 / minutes}


def check_rule(log: EventLog, r: AlertRule, end: float) -> tuple[float, float, int] | None:
    """One check of one rule, over the window ending at `end`: (value, limit, n) if it breached, else None."""
    cur, count = window_metrics(log, r.window_min, end), SAMPLES.get(r.metric, "n")
    if cur[count] < r.min_samples:
        return None                                    # too little data to judge: stay quiet
    limit = r.threshold
    if r.baseline_days:
        base = window_metrics(log, r.window_min, end - r.baseline_days * 86400)
        if base[count] < r.min_samples:
            return None                                # no trustworthy baseline yet
        limit = r.threshold * base[r.metric]
    value = cur[r.metric]
    breached = (value > limit) if r.op == ">" else (value < limit)
    return (value, limit, int(cur[count])) if breached else None


def evaluate_alerts(log: EventLog, rules: list[AlertRule], now: float | None = None) -> list[Alert]:
    """Day 86's rule: one check a minute, and a rule fires only if its last `for_min` checks all breached,
    so one bad minute can't page. Call it once a minute; it re-runs the past checks from the log."""
    now, fired = time.time() if now is None else now, []
    for r in rules:
        checks = [check_rule(log, r, now - i * 60) for i in range(r.for_min)]
        if all(checks):
            value, limit, n = checks[0]
            fired.append(Alert(r.name, r.severity, round(value, 4), round(limit, 4), n, now))
    return fired

# Day 86's four rules get its 10-minute "for" span. A percentile window must be shorter than the span
# (Day 86's watch-out), so latency looks at 5 minutes. availability and judge_quality aren't in Day 86's
# table: availability stays instant, since Day 90's outage drill times detection with it.
RULES = [
    AlertRule("availability", "error_rate", ">", 0.02, 5, 50, "page"),
    AlertRule("latency_p95", "p95_ms", ">", 1.5, 5, 25, "page", baseline_days=1, for_min=10),
    AlertRule("spend", "usd_per_hour", ">", 1.00, 60, 20, "ticket", for_min=10),
    AlertRule("online_quality", "online_pass_rate", "<", 0.95, 30, 100, "page", baseline_days=1, for_min=10),
    AlertRule("judge_quality", "judge_pass_rate", "<", 0.9, 60, 20, "ticket", baseline_days=1),
    AlertRule("thumbs_down", "thumbs_down_rate", ">", 2.0, 60, 30, "ticket", baseline_days=1, for_min=10),
]

if __name__ == "__main__":                    # the by-hand example: 20 requests, 3 bad, 2 thumbs-down
    import tempfile
    log, now = EventLog(Path(tempfile.mkdtemp()) / "demo.db"), time.time()
    q = "What prefetch value is safe on Orbit 3.2.x?"
    for i in range(20):
        e = RequestEvent(request_id=f"r{i:02}", ts=now - 60 + i, tenant_id="acme", route="/v1/ask",
                         model="gpt-6-luna", status=200, latency_ms=900 + 30 * i, citations=1)
        log.record(e)
        stale = i in (4, 11, 17)
        text = "On Orbit 2.x, set ORBIT_PREFETCH." if stale else "On 3.2.1 keep prefetch at 100 or below."
        score_request(log, e, Answer(text, ["troubleshooting-memory"]), ["troubleshooting-memory"], q)
        if i in (0, 4, 7, 9, 13, 15, 17, 19):
            log.add_score(e.request_id, "thumbs", i not in (4, 17), "user")
    m = window_metrics(log, 5, now)
    print({k: round(m[k], 3) for k in ("n", "online_pass_rate", "n_rated", "thumbs_down_rate")})
    slow = [800.0] * 90 + [6000.0] * 10
    print(f"mean {sum(slow) / len(slow):.0f} ms vs p95 {pct(slow, 95):.0f} ms")
    print("sample:", sum(in_sample(f"req-{i}") for i in range(1000)), "of 1000; stable:", in_sample("r04") == in_sample("r04"))
    print("alerts:", evaluate_alerts(log, RULES, now) or "none (n=20 is below every min_samples)")
