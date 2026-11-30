# tests/test_gate.py: the eval gate's pass/fail logic on made-up scores. No key, no database, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest -q
import pytest

from scripts.run_evals import GATES, check_gates, rate


def test_gate_passes_at_the_bars_and_fails_below_them():
    assert check_gates(dict(GATES)) == []                           # exactly at every bar: pass
    fails = check_gates(GATES | {"mrr": GATES["mrr"] - 0.01, "acl_leaks": 1})
    assert [f.split(" ")[0] for f in fails] == ["mrr", "acl_leaks"]   # one leak fails: lower is better


def test_rate_skips_checks_that_do_not_apply():
    rows = [{"faithfulness": True}, {"faithfulness": False}, {"faithfulness": None}]
    assert rate(rows, "faithfulness") == 0.5 and rate(rows, "cites_gold") == 0.0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
