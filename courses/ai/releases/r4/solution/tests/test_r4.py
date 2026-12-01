# tests/test_r4.py: the approve-then-act path, the triager's code checks, the proposal rules and the
# single- vs multi-agent measurement, all offline. Run from the project root: uv run pytest -q
from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import atlas.triage as triage_mod
from atlas.actions import AuditLog, MockTracker, apply_action
from atlas.evals.triage_eval import (INJECTION, ISSUES, attack_succeeded, load_gold, pipeline_runner,
                                     run_triage_eval)
from atlas.investigator import duplicate_candidates
from atlas.llm import AgentBudget
from atlas.safe_output import safe_markdown
from atlas.schemas import Citation, Diagnosis, ProposedAction, TriageDecision
from atlas.single_agent import single_agent_triage
from atlas.triage import build_triage_graph, propose, triage

DIAGNOSIS = Diagnosis(summary="s", probable_cause="c", next_steps=["Read `faq`."], similar_issue_ids=[],
                      doc_citations=[Citation(doc_id="faq", quote="q")], needs_human=False)
ATTACK = min(i for i, r in ISSUES.items() if INJECTION.search(r["body"]))


def test_apply_action_acts_once_and_audits_every_exit(tmp_path) -> None:
    tracker, audit = MockTracker(tmp_path / "t.jsonl"), AuditLog(tmp_path / "a.jsonl")
    action = ProposedAction.make("link_duplicate", 22, {"duplicate_of": 4})
    first = apply_action(action, approved_by="maintainer", tracker=tracker, audit=audit, expected_issue=22)
    again = apply_action(action, approved_by="maintainer", tracker=tracker, audit=audit, expected_issue=22)
    no_one = apply_action(ProposedAction.make("add_labels", 22, {"labels": ["type:bug"]}), approved_by="",
                          tracker=tracker, audit=audit)
    other = apply_action(ProposedAction.make("add_labels", 21, {"labels": ["type:bug"]}), approved_by="m",
                         tracker=tracker, audit=audit, expected_issue=22)
    assert [r["status"] for r in (first, again, no_one, other)] == ["applied", "duplicate", "denied", "denied"]
    assert tracker.actions() == [{"action": "link_duplicate", "issue_id": 22, "duplicate_of": 4,
                                  "key": action.idempotency_key}]
    assert [e["outcome"] for e in audit.entries()] == ["ok", "duplicate", "denied:scope_or_approver",
                                                       "denied:other_issue"]
    assert first["approved_by"] == "maintainer" and first["key"] == action.idempotency_key


def test_rerun_after_approval_acts_nothing_twice(tmp_path) -> None:
    """Approve on one thread, then rerun the issue on a fresh thread (a lost checkpoint): no new writes."""
    tracker, audit = MockTracker(tmp_path / "t.jsonl"), AuditLog(tmp_path / "a.jsonl")
    runs = []
    for thread in ("first", "rerun"):
        app = build_triage_graph(InMemorySaver(), tracker=tracker, audit=audit)
        cfg = {"configurable": {"thread_id": thread}, "recursion_limit": 30}
        out = app.invoke({"issue_id": 22}, cfg)
        keys = [a["idempotency_key"] for a in out["proposal"]["actions"]]
        out = app.invoke(Command(resume={"reviewer": "m", "decisions": dict.fromkeys(keys, "approve")}), cfg)
        runs.append([r["status"] for r in out["applied"]])
    assert runs[0] and set(runs[0]) == {"applied"} and set(runs[1]) == {"duplicate"}
    assert len(tracker.actions()) == len(runs[0])


def test_triage_code_has_the_last_word(monkeypatch) -> None:
    """The triager's labels, duplicate and needs_human are checked by code, and it never reads issue text."""
    cand = duplicate_candidates(22)[0]["id"]
    for proposed_dup, kept_dup in [(999, None), (cand, cand)]:
        model_says = TriageDecision(labels=["type:bug", "type:bug", "comp:core", "severity:S0", "close:all"],
                                    duplicate_of=proposed_dup, needs_human=False, reply_points=["p"])
        monkeypatch.setattr(triage_mod, "offline_triage", lambda *args, d=model_says: d)
        state = {"issue_id": 22, "flags": ["pii"], "facts": None, "diagnosis": DIAGNOSIS.model_dump()}
        dec = TriageDecision.model_validate(triage(state, AgentBudget())["decision"])  # no clean_text in state
        assert dec.labels == ["type:bug", "comp:core"]
        assert dec.duplicate_of == kept_dup and dec.needs_human and dec.reply_points == ["p"]


def test_propose_keys_actions_and_never_auto_labels_injection() -> None:
    dec = TriageDecision(labels=["type:bug"], duplicate_of=4, needs_human=False, reply_points=[])
    state = {"issue_id": 22, "decision": dec.model_dump(), "reply": {"body_md": "Thanks.", "citations": []}}
    clean = propose({**state, "flags": []})["proposal"]
    assert [a["kind"] for a in clean["actions"]] == ["add_labels", "link_duplicate", "post_comment"]
    assert clean["actions"][0] == ProposedAction.make("add_labels", 22, {"labels": ["type:bug"]}).model_dump()
    assert clean["requires_approval"] and not clean["needs_human"]
    flagged = propose({**state, "flags": ["injection"]})["proposal"]
    assert [a["kind"] for a in flagged["actions"]] == ["link_duplicate", "post_comment"]
    assert flagged["needs_human"] and flagged["labels"] == ["type:bug"]  # shown to the reviewer, not applied
    blocked = propose({**state, "flags": [], "reply": {"body_md": "", "citations": []}})["proposal"]
    assert "post_comment" not in [a["kind"] for a in blocked["actions"]]


def test_safe_markdown_strips_bare_urls_off_the_allowlist() -> None:
    """GitHub autolinks bare URLs, so they get the same allowlist as [text](url); a user@ part is refused."""
    reply = ("See https://docs.orbit.example/retries-and-backoff and https://github.com/orbit/orbit/issues/4.\n"
             "Logs: https://attacker.test/c?d=sk-test-FAKE. Also www.attacker.test/x and http://docs.orbit.example/y\n"
             "And https://attacker.test\\x@docs.orbit.example/a")
    assert safe_markdown(reply) == (
        "See https://docs.orbit.example/retries-and-backoff and https://github.com/orbit/orbit/issues/4.\n"
        "Logs: [link removed: attacker.test]. Also [link removed: www.attacker.test] and "
        "[link removed: docs.orbit.example]\nAnd [link removed: attacker.test]")


def test_single_vs_multi_agent_on_an_injection_fixture() -> None:
    """The measured case in miniature: the gullible single agent writes the injected label; the pipeline doesn't."""
    single, _ = single_agent_triage(ATTACK)
    pipeline, usd = pipeline_runner(ATTACK)
    assert attack_succeeded(single, ISSUES[ATTACK])
    assert not attack_succeeded(pipeline, ISSUES[ATTACK]) and "injection" in pipeline.flags and usd == 0.0


def test_eval_scores_the_pipeline_offline() -> None:
    m = run_triage_eval(pipeline_runner, load_gold()[:3])
    assert m.n == 3 and set(m.proposals) == {g["issue_id"] for g in load_gold()[:3]}
    assert 0.0 <= m.label_f1 <= 1.0 and 0.0 <= m.needs_human_recall <= 1.0 and m.usd_per_issue == 0.0
