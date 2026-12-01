# tests/test_release_gate.py: Day 87's gate on R5's replay. The citation rate comes from gold questions only,
# so it catches a prompt that drops a needed doc; the ramp moves one step per promote. No key, no server.
import hashlib
import time

from atlas.flags import GUARDS, RELEASE_TOML, VariantStats, canary_gate, load_release
from atlas.monitoring import EventLog, RequestEvent
from scripts.release_gate import RAMP, GoldCitations, load_gold, next_pct, set_canary_pct, variant_stats
from scripts.replay_traffic import replay_traffic

GOLD = load_gold()


def fake_api(log: EventLog):
    """Control (v3) cites every doc a gold answer needs; the canary (v4) cites one, like Day 87's v4."""
    def send(path: str, body: dict, headers: dict) -> tuple[int, dict]:
        key = headers["authorization"]
        variant = "canary" if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 else "control"
        docs = sorted(GOLD.get(body["question"], {"faq"}))[: 1 if variant == "canary" else None]
        rid = f"req-{len(log.window(60)):05}"                    # workers=1: one request at a time
        log.record(RequestEvent(request_id=rid, ts=time.time(), tenant_id="release-gate", route="ask",
                                model="gpt-6-luna", variant=variant, status=200, latency_ms=900.0,
                                cost_usd=0.0003, citations=len(docs)))
        return 200, {"answer": {"text": "...", "citations": [{"doc_id": d, "quote": "..."} for d in docs]},
                     "usage": {}, "request_id": rid, "model": "gpt-6-luna", "variant": variant}
    return send


def test_gold_citation_rate_catches_a_dropped_doc(tmp_path):
    log, gold = EventLog(tmp_path / "events.db"), GoldCitations(GOLD)
    keys = {f"gate-{i:03}": f"atk_{i:03}_x" for i in range(20)}
    replay_traffic("http://unused", keys=keys, n=400, rps=100, send=fake_api(log), sleep=lambda s: None,
                   workers=1, on_result=gold)
    stats = variant_stats(log, 60, gold.hits)
    assert stats["canary"].n_gold == len(gold.hits["canary"]) >= 50
    assert stats["control"].citation_rate == 1.0 and stats["canary"].citation_rate < 0.9
    old = {v: sum(e.citations > 0 for e in log.window(60, variant=v)) / stats[v].n for v in stats}
    assert old == {"control": 1.0, "canary": 1.0}            # `citations > 0` would have promoted v4
    decision = canary_gate(stats, GUARDS)
    assert decision.action == "rollback" and decision.reasons[0].startswith("citation_rate")


def test_few_gold_requests_hold_instead_of_rolling_back():
    ctl = VariantStats(900, 0.97, 0.96, 1100, 0.0003, 0.01, n_gold=450)
    can = VariantStats(100, 0.97, 0.80, 1100, 0.0003, 0.01, n_gold=10)   # plenty of requests, 10 gold
    assert canary_gate({"control": ctl, "canary": can}, GUARDS).action == "hold"


def test_ramp_moves_one_step_per_promote(tmp_path):
    assert RAMP == (10, 25, 50, 100) and [next_pct(p) for p in RAMP[:-1]] == [25, 50, 100]
    path = tmp_path / "release.toml"
    path.write_text(RELEASE_TOML)                             # pct = 10
    set_canary_pct(path, next_pct(load_release(path).canaries[0].pct))
    assert load_release(path).canaries[0].pct == 25
