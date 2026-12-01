# tests/test_integration.py: Day 89's 8 end-to-end tests at the HTTP boundary, plus the composition
# root itself, Day 90's chaos switch, Day 83's route scopes and Day 85's router with its cache check.
# No key, no Docker. Run: uv run pytest tests/test_integration.py -q
from __future__ import annotations

import os
from contextlib import ExitStack
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from atlas import quotas, resilience
from atlas.api.app import create_app
from atlas.api.models import Answer
from atlas.api.deps import build_deps, build_pools
from atlas.chaos import ChaosClient, set_chaos
from atlas.config import Settings
from atlas.flags import RELEASE_TOML
from atlas.jobs import load_open_issues
from atlas.model_router import cost_usd
from atlas.resilience import FakeAsyncClient, FaultInjector, RetryPolicy
from scripts.seed_tenants import seed_tenants

FAST = RetryPolicy(max_attempts=2, base_s=0.01, cap_s=0.02)     # tests shouldn't sleep for real


@pytest.fixture
def settings(tmp_path, monkeypatch) -> Settings:
    (tmp_path / "release.toml").write_text(RELEASE_TOML)         # Day 87: prompt.ask v3 -> v4 at 10%
    monkeypatch.setattr(quotas, "time", SimpleNamespace(time=lambda: 1_800_000_000.0))  # one rate window
    return Settings.from_env({"ATLAS_BACKEND": "stub", "ATLAS_REDIS_URL": "fake://",
                              "ATLAS_STATE_DIR": str(tmp_path),
                              "ATLAS_RELEASE_FILE": str(tmp_path / "release.toml"),
                              "ORBIT_DATA": os.environ.get("ORBIT_DATA", "datasets/orbit")})


@pytest.fixture
def boot(settings):
    """`api = boot()` starts the app (its lifespan runs the composition root) and seeds the four tenants.
    Booting inside the test, not in the fixture, makes a broken build_deps() fail the test itself."""
    with ExitStack() as stack:
        def start() -> TestClient:
            client = stack.enter_context(TestClient(create_app(settings)))
            client.keys = seed_tenants(client.app.state.deps.keys)
            return client
        yield start


def ask(c: TestClient, tenant: str | None, q: str = "How do retries back off?", path: str = "/v1/ask"):
    headers = {"Authorization": f"Bearer {c.keys[tenant]}"} if tenant else {}
    return c.post(path, json={"question": q}, headers=headers)


def test_0_composition_root_builds_one_of_each(settings):
    deps = build_deps(settings)
    assert deps.client is None and deps.services.name == "stub"   # stub backend: no OpenAI client at all
    assert deps.llms["gpt-6.1-terra"].models == ["gpt-6.1-terra", "gpt-6-luna"]   # pool m tries m first
    assert all(pool.breakers is deps.breakers for pool in deps.llms.values())    # one fuse per model, shared
    assert isinstance(deps.llms["gpt-6-luna"]._api, ChaosClient)  # outside prod, drills can fail it (Day 90)
    assert deps.cache.threshold == settings.cache_threshold and deps.chunks


def test_1_no_key_is_401(boot):
    api = boot()
    assert ask(api, None).status_code == 401
    assert api.post("/v1/ask", json={"question": "x"}, headers={"Authorization": "Bearer atk_x_y"}).status_code == 401


def test_2_tenants_are_isolated(boot):
    api = boot()
    q = "What lease_seconds do we use for the nightly ETL queue?"
    mine = ask(api, "acme", q).json()
    theirs = ask(api, "zephyr", q).json()
    assert any(c["doc_id"] == "acme/runbook" for c in mine["answer"]["citations"])
    assert all(not c["doc_id"].startswith("acme/") for c in theirs["answer"]["citations"])
    assert "900" not in theirs["answer"]["text"]                  # Acme's private value
    r = api.post("/v1/feedback", json={"request_id": mine["request_id"], "rating": "down"},
                 headers={"Authorization": f"Bearer {api.keys['zephyr']}"})
    assert r.status_code == 404                                   # a foreign id looks like no id


def test_3_rate_limit_61st_request(boot):
    api = boot()
    codes = [ask(api, "acme").status_code for _ in range(61)]     # free plan: 60 requests/minute
    assert codes[:60] == [200] * 60 and codes[60] == 429
    assert int(ask(api, "acme").headers["Retry-After"]) > 0


def test_4_cache_hits_are_per_tenant(boot):
    api = boot()
    q = "How do I fix ORB-1101 errors?"
    assert ask(api, "acme", q).json()["cached"] is False
    assert ask(api, "acme", q).json()["cached"] is True
    assert ask(api, "zephyr", q).json()["cached"] is False        # same words, other tenant: miss

def test_5_fallback_then_degraded(boot):
    api = boot()
    deps = api.app.state.deps
    deps.llms, deps.breakers = build_pools(FakeAsyncClient(FaultInjector({}, down={"gpt-6-luna"})),
                                           list(deps.llms), policy=FAST)
    body = ask(api, "acme", "How do workers send heartbeats?").json()
    assert body["fallback"] is True and body["model"] == "gpt-6.1-terra"
    deps.llms, deps.breakers = build_pools(FakeAsyncClient(FaultInjector({}, down=set(deps.llms))),
                                           list(deps.llms), policy=FAST)
    r = ask(api, "acme", "How does the dead letter queue work?")
    assert r.status_code == 200 and r.json()["degraded"] is True   # an answer, never a 500


def test_6_sse_has_citations_and_ends_with_done(boot):
    api = boot()
    r = ask(api, "acme", path="/v1/ask/stream")
    names = [line.removeprefix("event: ") for line in r.text.splitlines() if line.startswith("event: ")]
    assert r.status_code == 200 and "citation" in names and names[-1] == "done"


def test_7_canary_bucket_is_stable(boot):
    api = boot()
    for q in ["How do retries back off?", "What is a lease?", "How do I pause a queue?"]:
        assert ask(api, "zephyr", q).status_code == 200
    variants = {e.variant for e in api.app.state.deps.events.window(5, tenant_id="zephyr")}
    assert len(variants) == 1                                     # one user, one variant, every time


def test_8_one_event_row_per_request(boot):
    api = boot()
    ids = [ask(api, "zephyr", q).json()["request_id"] for q in ["What is Orbit?", "What is a flow?"]]
    ids.append(ask(api, "zephyr", "What is Orbit?").json()["request_id"])   # a cache hit
    rows = api.app.state.deps.events.window(5, tenant_id="zephyr")
    assert sorted(e.request_id for e in rows) == sorted(ids)
    assert [e.cost_usd > 0 for e in sorted(rows, key=lambda e: e.ts)] == [True, True, False]


def test_9_chaos_switch_forces_a_fallback(boot, monkeypatch):    # Day 90's drill switch, offline
    api = boot()
    monkeypatch.setattr(resilience, "backoff_s", lambda *a, **k: 0.0)   # retry without sleeping
    ops = api.app.state.deps.ops_redis
    set_chaos(ops, {"gpt-6-luna"}, actor="test", reason="drill rehearsal")
    try:
        body = ask(api, "acme", "How do workers send heartbeats?").json()
        assert body["fallback"] is True and body["model"] == "gpt-6.1-terra"
    finally:
        set_chaos(ops, set(), actor="test", reason="drill over")   # the switch lives in shared Redis


def test_10_scopes_gate_routes(boot):                             # Day 83: one scope per route
    api = boot()
    issue = {"issue_id": min(load_open_issues())}
    auth = lambda tenant: {"Authorization": f"Bearer {api.keys[tenant]}"}
    assert api.post("/v1/triage", json=issue, headers=auth("zephyr")).status_code == 403   # no triage scope
    assert api.post("/v1/triage", json=issue, headers=auth("orbit-maintainers")).status_code == 200
    with pytest.raises(ValueError):                                # a typo'd scope is refused at issue time
        api.app.state.deps.keys.issue("acme", "free", {"triage:write"})


def test_11_router_escalates_and_caches_only_checked_answers(boot):   # Day 85
    api = boot()
    deps = api.app.state.deps
    real, calls = deps.services, []

    def unsure_on(models: set[str]):                               # these models answer "I don't know."
        async def ask(question: str, **kw):
            o = await real.ask(question, **kw)
            calls.append((o.meta.model, o.input_tokens, o.output_tokens))
            if o.meta.model in models:
                o.answer = Answer(text="I don't know.", citations=[])
            return o
        return replace(real, ask=ask)

    deps.services = unsure_on({"gpt-6-luna"})
    q = "How do workers send heartbeats?"
    first = ask(api, "acme", q).json()
    assert first["escalated"] is True and first["model"] == "gpt-6.1-terra" and first["answer"]["citations"]
    row = deps.events.get(first["request_id"])
    assert [c[0] for c in calls] == ["gpt-6-luna", "gpt-6.1-terra"] and row.model == "gpt-6.1-terra"
    assert row.cost_usd == pytest.approx(sum(cost_usd(*c) for c in calls))   # both calls are billed
    assert ask(api, "acme", q).json()["cached"] is True           # Terra's checked answer was stored
    deps.services = unsure_on({"gpt-6-luna", "gpt-6.1-terra"})
    q = "How do I pause a queue?"
    assert [ask(api, "acme", q).json()["cached"] for _ in range(2)] == [False, False]   # never stored
