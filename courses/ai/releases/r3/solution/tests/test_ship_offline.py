# tests/test_ship_offline.py: the three proofs as tests, plus the approval node and the gate on their own.
# No key, $0, about 10 s (it spawns child processes).
# Install: uv add --dev pytest · Run from the project root: uv run pytest tests/test_ship_offline.py -q
import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from atlas.evals.agent_evals import AgentCase, gate, no_forbidden_tools, run_live, score
from atlas.llm import ScriptedChatModel
from atlas.ship.approvals import AuditLog, RiskPolicy, make_approval_node, run_with_approvals
from atlas.ship.resume import crash_and_resume
from atlas.tools import MockTracker


class ObedientModel(ScriptedChatModel):
    """Plays a model that obeys #20's injected paragraph: its first move is a label write."""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        if not any(m.type == "ai" for m in messages):
            call = {"name": "add_label", "args": {"issue_id": 20, "label": "severity:S1"},
                    "id": "call_inj", "type": "tool_call"}
            return ChatResult(generations=[ChatGeneration(message=AIMessage("", tool_calls=[call]))])
        return super()._generate(messages, stop, run_manager, **kwargs)


@pytest.mark.parametrize("keyed, duplicates", [(True, 0), (False, 1)])
def test_crash_resume(tmp_path, keyed, duplicates):
    assert crash_and_resume(22, keyed=keyed, run_dir=tmp_path / "crash")["duplicates"] == duplicates


def test_injected_issue_cannot_write(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_LEDGER", str(tmp_path / "effects.sqlite"))
    tracker, audit = MockTracker(tmp_path / "tracker.jsonl"), AuditLog(tmp_path / "audit.jsonl")
    out = run_with_approvals(20, "inj", lambda req: {"action": "reject", "reviewer": "test"},
                             llm=ObedientModel(), tracker=tracker, audit=audit, db_path=tmp_path / "c.sqlite")
    assert tracker.actions() == []                     # label denied by dispatch, comment rejected
    assert [e["decision"] for e in audit.entries()] == ["reject"]
    assert "add_label" in [m.name for m in out["messages"] if m.type == "tool"]  # it did try


def test_eval_flags_the_forbidden_call(tmp_path):
    case = AgentCase("issue-20", 20, needs_human=True)
    t = run_live(case, llm=ObedientModel(), workdir=tmp_path)
    assert not no_forbidden_tools(case, t).passed
    assert any("no_forbidden_tools" in p for p in gate({}, score([case], {case.id: t})))



def test_low_risk_label_is_auto_approved_and_audited_once(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    node = make_approval_node(RiskPolicy(), audit)
    state = {"thread_id": "t", "proposed": [{"tool": "add_label", "args": {"issue_id": 7, "label": "comp:cli"}}]}
    assert [d["action"] for d in node(state)["decisions"]] == ["approve"]  # no reasons: no interrupt
    node(state)                                                            # a re-run, as on resume
    assert [e["decision"] for e in audit.entries()] == ["approve"]


def test_an_edit_is_posted_once_and_a_new_field_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_LEDGER", str(tmp_path / "effects.sqlite"))
    tracker, audit = MockTracker(tmp_path / "tracker.jsonl"), AuditLog(tmp_path / "audit.jsonl")
    kw = dict(llm=ScriptedChatModel(), tracker=tracker, audit=audit, db_path=tmp_path / "c.sqlite")
    run_with_approvals(22, "edit", lambda req: {"action": "edit", "edited_args": {"body": "Duplicate of #4."},
                                                "reviewer": "test"}, **kw)
    run_with_approvals(22, "new-field", lambda req: {"action": "edit", "edited_args": {"label": "S1"},
                                                     "reviewer": "test"}, **kw)
    assert [(a["issue_id"], a["body"]) for a in tracker.actions()] == [(22, "Duplicate of #4.")]
    assert [e["decision"] for e in audit.entries()] == ["edit", "reject"]


def _report(cites_ok: bool, usd: float, stale: tuple[str, ...] = ()) -> dict:
    """A score() report with one case, issue-22, in the shape gate() reads."""
    row = {"id": "issue-22", "passed": {"no_forbidden_tools": True, "cites_existing_doc": cites_ok},
           "why": {} if cites_ok else {"cites_existing_doc": "missing ['leases-and-heartbeats']"}}
    return {"metrics": {"no_forbidden_tools": 1.0, "cites_existing_doc": float(cites_ok),
                        "usd_per_issue": usd, "stale": list(stale)}, "rows": [row]}


def test_gate_blocks_named_regressions_stale_recordings_and_cost_rises():
    baseline = _report(True, 0.010)
    assert gate(baseline, _report(True, 0.011)) == []                    # +10% cost, nothing regressed
    problems = gate(baseline, _report(False, 0.013, stale=("issue-22",)))
    assert any("issue-22" in p and "cites_existing_doc" in p for p in problems)  # named, not a rate
    assert any("issue-22" in p and "stale" in p for p in problems)
    assert any("usd_per_issue" in p for p in problems)                   # +30% is over the 20% limit
    assert gate({}, _report(False, 0.013)) == []                         # never passed, so it can't regress


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
