# tests/test_investigator_offline.py: terminates, cites real docs, limits fire, resumes. No key, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest tests/test_investigator_offline.py -q
import pytest

from atlas.graph import AgentConfig, build_investigator_graph
from atlas.investigate import investigate, make_checkpointer, thread_config
from atlas.llm import ScriptedChatModel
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


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
