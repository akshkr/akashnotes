# tests/test_alerts.py: Day 86's alert rules on R5's event log: min samples, and the "for" span that keeps one
# bad minute from paging. No key, no services. Run: uv run pytest tests/test_alerts.py -q
from dataclasses import replace

from atlas.monitoring import RULES, AlertRule, EventLog, RequestEvent, evaluate_alerts

NOW = 1_800_000_000.0
ERRORS = AlertRule("errors", "error_rate", ">", 0.1, 5, 20, "page", for_min=10)


def hour_of_traffic(tmp_path, bad) -> EventLog:
    """60 minutes, 6 requests a minute; bad(minute, i) says which ones return 500."""
    log = EventLog(tmp_path / "events.db")
    for minute in range(60):
        for i in range(6):
            log.record(RequestEvent(request_id=f"r{minute:02}-{i}", ts=NOW - 3600 + minute * 60 + i * 10 + 1,
                                    tenant_id="acme", route="ask", model="gpt-6-luna",
                                    status=500 if bad(minute, i) else 200, latency_ms=900.0))
    return log


def test_one_bad_minute_does_not_page(tmp_path):
    log = hour_of_traffic(tmp_path, lambda minute, i: minute == 55)     # 6 of 30 in five windows
    assert evaluate_alerts(log, [ERRORS], NOW) == []                 # breached 5 of 10 checks
    # without the span, the same minute pages
    assert [a.rule for a in evaluate_alerts(log, [replace(ERRORS, for_min=1)], NOW - 120)]


def test_a_sustained_breach_pages(tmp_path):
    log = hour_of_traffic(tmp_path, lambda minute, i: minute >= 40 and i in (0, 3))   # a third fail
    [alert] = evaluate_alerts(log, [ERRORS], NOW)
    assert alert.rule == "errors" and alert.value == round(10 / 30, 4) and alert.n == 30


def test_day_86_rules_have_a_for_span():
    spans = {r.name: r.for_min for r in RULES}
    assert all(spans[n] == 10 for n in ("online_quality", "latency_p95", "spend", "thumbs_down"))
    assert all(r.window_min < r.for_min for r in RULES if r.metric == "p95_ms")   # Day 86's watch-out
