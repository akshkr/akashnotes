# atlas/evals/checks.py: Day 20's checks, trimmed to the two R1 needs (exact, set_match). Stdlib, $0.
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


Check = Callable[[dict, Any], CheckResult]          # (gold case, prediction) -> verdict


def _get(pred: Any, field: str) -> Any:
    return pred.get(field) if isinstance(pred, dict) else getattr(pred, field, None)


def _norm(value: Any) -> Any:
    """One null convention: None, "", "unknown" and "n/a" all mean "not stated"."""
    if isinstance(value, str):
        value = value.strip().lower()
        return None if value in {"", "unknown", "n/a", "none", "null"} else value
    return value


def exact(field: str) -> Check:
    def check(case: dict, pred: Any) -> CheckResult:
        want, got = _norm(case[field]), _norm(_get(pred, field))
        return CheckResult(field, want == got, "" if want == got else f"want {want!r}, got {got!r}")
    return check


def set_match(field: str) -> Check:
    def check(case: dict, pred: Any) -> CheckResult:
        want, got = set(case[field] or []), set(_get(pred, field) or [])   # None and [] both mean "none"
        detail = "" if want == got else f"missing {sorted(want - got)}, extra {sorted(got - want)}"
        return CheckResult(field, want == got, detail)
    return check
