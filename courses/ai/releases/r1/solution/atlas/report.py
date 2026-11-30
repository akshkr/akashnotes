# atlas/report.py: NEW. RunSummary + EvalReports -> the numbers-first README section (markdown).
# Stdlib only; reads saved results, so it's offline and free.
from atlas.evals.runner import FIELDS, EvalReport
from atlas.pipeline import RunSummary

FIXTURES = {"vague": [10, 28, 37, 54, 62], "non-English": [25, 63, 97, 130, 188], "very long": [227],
            "injection attempt": [20, 46, 92, 159, 180, 204]}     # datasets/orbit/README.md


def metrics_table(run: RunSummary, dev: EvalReport, held: EvalReport, docs: RunSummary | None) -> list[str]:
    da, ha = dev.field_accuracy, held.field_accuracy
    per_1k = lambda s: 1000 * s.cost_usd / max(s.n - s.skipped, 1)
    rows = [f"| Pass rate (all 6 fields right) | dev {dev.pass_rate:.0%} · held-out {held.pass_rate:.0%} "
            f"| {dev.meta['n']} + {held.meta['n']} gold issues, exact match (sets for lists) |"]
    rows += [f"| `{f}` | dev {da[f]:.0%} · held-out {ha[f]:.0%} | per-field exact match |" for f in FIELDS]
    rows += [f"| $/1k issues | ${per_1k(run):.2f} | run cost / records x 1000, re-asks included |",
             f"| Latency per issue | p50 {run.p50_s:.1f} s · p95 {run.p95_s:.1f} s | wall clock per record, re-asks included |",
             f"| Throughput | {run.per_min:.0f} issues/min at concurrency {run.concurrency} | finished records / wall minutes |",
             f"| Needs review · failed | {run.needs_review} · {run.failed} of {run.n} | checks still failing after 3 tries · errors |",
             f"| Cache hit rate · SDK retries | {run.cache_hit_rate:.0%} · {run.sdk_retries} | cached / input tokens · retry log lines |"]
    if docs:
        rows.append(f"| $/1k docs · p95 | ${per_1k(docs):.2f} · {docs.p95_s:.1f} s | {docs.n} pages; spot-checked, no gold |")
    return ["| Metric | Value | Method |", "|---|---|---|", *rows]

def known_failures(dev: EvalReport, held: EvalReport, rows: dict[int, dict]) -> list[str]:
    out = []
    for f in FIELDS:
        ids = [i for r in (dev, held) for i, name, _ in r.failures() if name == f]
        if ids:
            out.append(f"- `{f}` wrong on {len(ids)} gold issues: {ids}")
    for name, ids in FIXTURES.items():
        seen = []
        for i in ids:
            r = rows.get(i)
            rec = (r or {}).get("record") or {}
            seen.append(f"#{i} {r['status']} {rec.get('type')}/{rec.get('severity')}" if r else f"#{i} not run")
        out.append(f"- {name} fixtures: {', '.join(seen)}")
    return out


def build_report(run: RunSummary, dev: EvalReport, heldout: EvalReport, *,
                 docs: RunSummary | None = None, rows: dict[int, dict] | None = None) -> str:
    m = dev.meta
    head = [f"## R1 numbers: {m.get('prompt')} ({m.get('sha')}) on {m.get('model')}, effort {m.get('effort')}", ""]
    tail = ["", "Prices as of 2026-11; verify at https://developers.openai.com/api/docs/pricing", "",
            "### Known failures", "", *known_failures(dev, heldout, rows or {})]
    return "\n".join(head + metrics_table(run, dev, heldout, docs) + tail) + "\n"
