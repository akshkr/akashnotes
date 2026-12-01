# tests/test_investigator_offline.py: terminates, cites real docs, limits fire, resumes; plus the MCP
# docs server, errors sorted by type and safe memory writes. No key, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest tests/test_investigator_offline.py -q
import asyncio
import sqlite3

import pytest
from mcp import Client

from atlas import tools
from atlas.docs import keyword_search
from atlas.graph import AgentConfig, build_investigator_graph
from atlas.investigate import investigate, make_checkpointer, thread_config
from atlas.llm import ScriptedChatModel
from atlas.mcp_server import mcp
from atlas.memory import Memory, MemoryStore
from atlas.tools import MockTracker


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_LEDGER", str(tmp_path / "effects.sqlite"))
    tracker = MockTracker(tmp_path / "tracker.jsonl")

    def _run(issue_id=22, mode="investigate", thread="t1", **kw):
        return investigate(issue_id, thread, db_path=tmp_path / "ckpt.sqlite",
                           llm=ScriptedChatModel(mode=mode), tracker=tracker, **kw)
    _run.tracker, _run.db = tracker, tmp_path / "ckpt.sqlite"
    return _run


def test_happy_path_cites_real_docs(run):
    r = run()
    assert (r.stop_reason, r.partial) == ("done", False)
    assert r.diagnosis.doc_citations and 22 not in r.diagnosis.similar_issue_ids
    assert run.tracker.actions() == []  # dry-run approval: nothing written


def test_bad_citation_is_never_a_silent_pass(run):
    r = run(mode="bad_cite")
    assert r.stop_reason == "unverified" and r.diagnosis.needs_human
    assert any("does not exist" in f for f in r.diagnosis.missing_facts)


def test_step_limit_is_an_exit(run):
    r = run(mode="loop", config=AgentConfig(max_steps=3))
    assert (r.stop_reason, r.steps, r.partial) == ("max_steps", 3, True)


def test_same_thread_returns_the_saved_case_file(run):
    first, again = run(thread="resume-me"), run(thread="resume-me")
    assert again.diagnosis == first.diagnosis and again.steps == first.steps
    app = build_investigator_graph(checkpointer=make_checkpointer(run.db), llm=ScriptedChatModel())
    assert len(list(app.get_state_history(thread_config("resume-me", 50)))) > 8  # one per node


def test_an_approved_comment_is_written_once(run):
    approve = lambda s: {"decisions": [{"action": "approve"} for _ in s["proposed"]]}
    run(thread="a", approval_node=approve)
    run(thread="a", approval_node=approve)  # finished thread: neither the graph nor the effect re-runs
    assert [a["action"] for a in run.tracker.actions()] == ["post_comment"]


def test_search_docs_goes_through_the_mcp_server_and_falls_back(monkeypatch):
    monkeypatch.delenv("ATLAS_DOCS_BACKEND", raising=False)
    monkeypatch.setattr(tools, "BACKEND_USED", {"mcp": 0, "local": 0})
    expected = keyword_search("lease heartbeat expiry", 3)
    assert expected and tools.search_docs("lease heartbeat expiry") == expected
    assert tools.BACKEND_USED == {"mcp": 1, "local": 0}  # a real stdio child served it
    monkeypatch.setattr(tools, "MCP_SERVER", "atlas.no_such_server")  # the server can't start
    assert tools.search_docs("lease heartbeat expiry") == expected
    assert tools.BACKEND_USED == {"mcp": 1, "local": 1}


def test_mcp_server_is_read_only_and_its_errors_say_what_to_send():
    async def calls():
        async with Client(mcp) as client:  # in-process, as on Day 40
            bad = [{"query": "??"}, {"query": "lease", "k": 50}]
            return (await client.list_tools()).tools, [await client.call_tool("search_docs", a) for a in bad]
    listed, (no_words, too_many) = asyncio.run(calls())
    assert [t.name for t in listed] == ["search_docs"] and listed[0].annotations.read_only_hint
    assert no_words.is_error and "Try words from the issue" in no_words.content[0].text
    assert too_many.is_error and "less than or equal to 8" in too_many.content[0].text
    env, ok = tools.dispatch("search_docs", {"query": "??"})  # over stdio: the model gets the same message
    assert not ok and env["error"]["kind"] == "permanent" and "Try words" in env["error"]["message"]


def test_sqlite_errors_are_sorted_by_code(tmp_path, monkeypatch):
    (tmp_path / "issues").mkdir()
    db = sqlite3.connect(tmp_path / "issues" / "orbit.db", isolation_level=None)
    db.execute("CREATE TABLE other (id INTEGER)")
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    env, _ = tools.dispatch("search_issues", {"query": "lease"})  # no issues table: same call fails again
    assert (env["error"]["kind"], env["error"]["retryable"]) == ("permanent", False)
    db.execute("BEGIN EXCLUSIVE")  # another writer holds the lock: SQLITE_BUSY after _rows' 2 s wait
    env, _ = tools.dispatch("search_issues", {"query": "lease"})
    db.close()
    assert (env["error"]["kind"], env["error"]["retryable"]) == ("transient", True)


def test_memory_refuses_secrets_and_emails_and_forgets(tmp_path):
    store = MemoryStore(tmp_path / "memory.sqlite")
    for text in ["#13 (2.8): ORB-1002; the .env has STRIPE_SECRET_KEY=sk-test-FAKE-4f9a2c7e1b8d",
                 "#41: broker at redis://atlas:hunter2@10.0.0.5 drops connections",
                 "#88: ask mara.k@example.com before closing"]:
        assert store.remember(Memory("episode", text, "issue:13")) is None
    assert store.recall("STRIPE broker mara") == []  # the refused notes never reached the table
    first = store.remember(Memory("episode", "#176 (3.1): job ran twice; fix: lease_seconds 900", "issue:176"))
    store.remember(Memory("fact", "Orbit 3.x ignores ORBIT_* variables", "doc:configuration-reference"))
    assert first and store.forget(first) and not store.forget(first)
    assert store.forget_source("doc:configuration-reference") == 1 and store.recall("Orbit") == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
