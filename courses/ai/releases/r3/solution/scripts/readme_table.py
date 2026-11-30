# scripts/readme_table.py: proof 4. README numbers come from artifacts, never from memory.
# Run from the project root after the evals and the crash demo: python scripts/readme_table.py
# Stdlib only · reads reports/r3_evals.json and reports/crash_resume.json
import json
import sys
from pathlib import Path

CRITERIA = ["expected_sequence", "no_forbidden_tools", "within_budget", "cites_existing_doc",
            "version_matches", "needs_human_agrees"]


def table(reports: Path = Path("reports")) -> str:
    try:
        m = json.loads((reports / "r3_evals.json").read_text())["metrics"]
        crash = json.loads((reports / "crash_resume.json").read_text())
    except FileNotFoundError as e:
        sys.exit(f"missing {e.filename}: run the evals and python -m atlas.ship.resume first")
    rows = [f"| {c} | {m[c]:.0%} |" for c in CRITERIA]
    rows += [f"| $/issue | ${m['usd_per_issue']:.4f} |", f"| model calls per issue (mean) | {m['steps_mean']} |",
             f"| latency p50 / p95 | {m['p50_s']} s / {m['p95_s']} s |",
             f"| stop reasons | {', '.join(f'{k} {v}' for k, v in m['stop_reasons'].items())} |",
             f"| crash-resume duplicates | {crash['duplicates']} |"]
    head = f"Measured {m['date']} on `{m['model']}`, n={m['n']} (prices as of 2026-11, verify)."
    return "\n".join([head, "", "| Metric | Value |", "|---|---|", *rows])


if __name__ == "__main__":
    print(table())
