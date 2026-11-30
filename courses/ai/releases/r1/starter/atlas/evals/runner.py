# atlas/evals/runner.py: Days 20-21's report + gate, now scoring pipeline output. Needs a key only
# to produce records (evaluate); scoring saved records is offline and free.
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from atlas.config import DATA_DIR
from atlas.evals.checks import Check, CheckResult, exact, set_match
from atlas.pipeline import run_pipeline
from atlas.schemas import IssueRecord, load_jsonl

FIELDS = ("type", "components", "severity", "orbit_version", "python_version", "error_codes")
CHECKS: list[Check] = [(set_match if f in {"components", "error_codes"} else exact)(f) for f in FIELDS]


@dataclass
class CaseResult:
    issue_id: int
    checks: list[CheckResult]
    prediction: dict | None
    cost_usd: float = 0.0
    latency_s: float = 0.0
    error: str = ""

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)


@dataclass
class EvalReport:
    results: list[CaseResult]
    meta: dict = field(default_factory=dict)          # split, prompt, sha, model, effort, n

    @property
    def pass_rate(self) -> float:
        return sum(r.passed for r in self.results) / max(len(self.results), 1)

    @property
    def field_accuracy(self) -> dict[str, float]:
        return {f: sum(c.passed for r in self.results for c in r.checks if c.name == f) / len(self.results)
                for f in FIELDS}

    def failures(self) -> list[tuple[int, str, str]]:
        return [(r.issue_id, c.name, c.detail) for r in self.results for c in r.checks if not c.passed]

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"meta": self.meta, "pass_rate": self.pass_rate, "field_accuracy": self.field_accuracy,
                "results": [asdict(r) | {"passed": r.passed} for r in self.results]}
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> "EvalReport":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        results = [CaseResult(**{**r, "checks": [CheckResult(**c) for c in r["checks"]]})
                   for r in ({k: v for k, v in r.items() if k != "passed"} for r in raw["results"])]
        return cls(results, raw["meta"])


def load_gold(split: str, sample: int | None = None) -> dict[int, IssueRecord]:
    rows = sorted(load_jsonl(DATA_DIR / "eval" / "extraction_gold.jsonl"), key=lambda g: g["issue_id"])
    rows = {"dev": rows[:20], "heldout": rows[20:], "all": rows}[split][:sample]
    return {g["issue_id"]: IssueRecord.model_validate({k: v for k, v in g.items() if k != "issue_id"})
            for g in rows}

def score_rows(rows: list[dict], gold: dict[int, IssueRecord], meta: dict) -> EvalReport:
    by_id, results = {r["id"]: r for r in rows}, []
    for issue_id, g in gold.items():
        row = by_id.get(issue_id, {})
        pred, want = row.get("record"), g.model_dump()
        error = "" if pred else "; ".join(row.get("errors") or ["no row"])
        verdicts = [check(want, pred) for check in CHECKS]
        if pred is None:                              # no record: every check fails, with the reason
            verdicts = [CheckResult(v.name, False, error) for v in verdicts]
        results.append(CaseResult(issue_id, verdicts, pred, row.get("cost_usd", 0.0),
                                  row.get("latency_s", 0.0), error))
    return EvalReport(results, {**meta, "n": len(gold), "created": time.strftime("%Y-%m-%dT%H:%M:%S")})


async def evaluate(split: str, *, sample: int | None = None, client=None,
                   out_dir: Path = Path("out/eval")) -> EvalReport:
    gold = load_gold(split, sample)
    await run_pipeline("issues", ids=set(gold), out_dir=out_dir / split, budget_usd=0.05, client=client)
    rows = load_jsonl(out_dir / split / "issue_records.jsonl")
    prov = next((r for r in rows if "prompt" in r), {})
    return score_rows(rows, gold, {"split": split, **{k: prov.get(k) for k in ("prompt", "sha", "model", "effort")}})


def gate(report: EvalReport, *, threshold: float, min_field: float = 0.6) -> int:
    """Day 20's CI gate: 1 blocks the merge. A run that produced no records scores 0% and fails."""
    problems = [f"pass_rate {report.pass_rate:.2f} < {threshold:.2f}"] if report.pass_rate < threshold else []
    problems += [f"{n} {acc:.2f} < {min_field:.2f}" for n, acc in report.field_accuracy.items() if acc < min_field]
    print("FAIL: " + "; ".join(problems) if problems else f"PASS: pass_rate {report.pass_rate:.2f} >= {threshold:.2f}")
    return 1 if problems else 0
