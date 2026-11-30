# scripts/launch_report.py: results/*.json -> README's numbers-first block; eval floors for the release.
# Stdlib only. Run: python -m scripts.launch_report results > results/README_numbers.md
#   --gate eval_thresholds.toml : exit 1 if any eval is below its floor (or missing)
#   --sample                    : print a README from SAMPLE data (illustrative, not measured)
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
import tomllib
from pathlib import Path


def record_eval(results_dir: Path, suite: str, metric: str, value: float, n: int, dataset: str) -> None:
    """Call once per headline metric at the end of each eval runner (Days 47, 59, 75, 76)."""
    results_dir.mkdir(parents=True, exist_ok=True)
    with (results_dir / "evals.jsonl").open("a") as f:
        f.write(json.dumps({"suite": suite, "metric": metric, "value": value, "n": n, "dataset": dataset}) + "\n")


def load(results_dir: Path, name: str, default):
    p = results_dir / name
    if not p.exists():
        return default
    if name.endswith(".jsonl"):
        return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    return json.loads(p.read_text())


def gate_evals(results_dir: Path, thresholds: Path) -> list[str]:
    floors = tomllib.loads(thresholds.read_text())["floors"]
    seen = {f"{e['suite']}.{e['metric']}": e["value"] for e in load(results_dir, "evals.jsonl", [])}
    return [f"{k}: {seen.get(k, 'missing')} < {v}" for k, v in floors.items() if not (k in seen and seen[k] >= v)]

def fmt(x, spec: str = ".3f") -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else format(x, spec)


def max_sustained(load_steps: list[dict]) -> dict:
    """The highest step with no 5xx, no own 429s and p95 within 1.5x of the lightest step: left of the knee."""
    base = load_steps[0]["p95_ms"] if load_steps else math.nan
    good = [r for r in load_steps if r["error_rate"] == 0 and r["own_429_rate"] == 0 and r["p95_ms"] <= 1.5 * base]
    return max(good, key=lambda r: r["rps_target"], default={})


def build_readme(results_dir: Path) -> str:
    meta, evals = load(results_dir, "meta.json", {}), load(results_dir, "evals.jsonl", [])
    slo, drill = load(results_dir, "slo.json", {"slos": [], "cost": {}}), load(results_dir, "drill.json", {})
    top, fails = max_sustained(load(results_dir, "load_stage_b.json", [])), load(results_dir, "known_failures.json", [])
    cost, volume = slo["cost"], meta.get("asks_per_day", {})
    out = [f"## Atlas {meta.get('tag', 'r5.0.0')}: numbers first", "",
           f"Measured {meta.get('date', time.strftime('%Y-%m-%d'))} on `{meta.get('model', 'gpt-6-luna')}`. "
           "Method and raw tables: [LAUNCH_REPORT.md](LAUNCH_REPORT.md). Prices as of 2026-11; verify at the provider.",
           "", "| Evals | Value | n | Dataset |", "|---|---|---|---|"]
    out += [f"| {e['suite']}: {e['metric']} | {fmt(e['value'])} | {e['n']} | {e['dataset']} |" for e in evals]
    out += ["", "| Cost (USD) | p50 | p95 | cache hit |", "|---|---|---|---|"]
    out += [f"| $/request, {route} | {fmt(c['p50'], '.5f')} | {fmt(c['p95'], '.5f')} | {fmt(c['cache_hit'], '.0%')} |"
            for route, c in cost.items()]
    month = cost.get("ask", {}).get("mean", math.nan) * sum(volume.values()) * 30
    out += [f"| Monthly ask projection, USD: {sum(volume.values()):,} asks/day, {len(volume)} tenants (stated volume) "
            f"| {fmt(month, ',.2f')} | | |"]

    out += ["", "| Latency, capacity, reliability | Value |", "|---|---|",
            f"| ask p50 / p95, ms, at {fmt(top.get('rps_target'), 'g')} rps | "
            f"{fmt(top.get('p50_ms'), '.0f')} / {fmt(top.get('p95_ms'), '.0f')} |",
            f"| TTFT p95, ms (one-chunk stream: equals answer time) | {fmt(top.get('ttft_p95_ms'), '.0f')} |",
            f"| investigate p95, ms (event log) | {fmt(cost.get('investigate', {}).get('p95_ms'), '.0f')} |",
            f"| Max sustained load before 429s or the knee | {fmt(top.get('rps_target'), 'g')} rps, "
            f"{fmt(top.get('tokens_per_min'), ',.0f')} TPM |",
            f"| Chaos drill: availability / fallback share | "
            f"{fmt(drill.get('availability'), '.2%')} / {fmt(drill.get('fallback_share'), '.0%')} |",
            f"| Chaos drill: detect / mitigate / alerts clear | {fmt(drill.get('mttd_s'), 'g')} s / "
            f"{fmt(drill.get('mitigated_s'), 'g')} s / {fmt(drill.get('mttr_s'), 'g')} s |"]
    out += [f"| SLO {r['name']}: actual vs target (budget left) | {fmt(r['actual'], '.2%')} vs {r['target']:.1%} "
            f"({fmt(r['budget_left'], '.0%')}) |" for r in slo["slos"]]
    top3 = sorted(fails, key=lambda f: -f["count"])[:3]
    out += ["", "**Known failures** (top 3 by count):"]
    out += [f"{i}. {f['failure']}: {f['count']} cases ({f['issue']})" for i, f in enumerate(top3, 1)]
    out += ["", f"**Demo:** {meta.get('demo_url', '<demo url>')} · 2-minute video: {meta.get('video_url', '<video>')}",
            "", f"**Tags:** `{meta.get('tag', 'r5.0.0')}` is this release. `r5-reference` is the course's reference "
            "solution (R1-R5 complete); `git checkout r5-reference` to compare, or to continue from it on Day 91."]
    return "\n".join(out)

SAMPLE = {   # SAMPLE DATA, illustrative shapes only: run the real scripts for your numbers
    "meta.json": {"tag": "r5.0.0", "date": "SAMPLE (not a measurement)", "demo_url": "<demo url>",
                  "asks_per_day": {"acme": 2000, "zephyr": 1000, "orbit-maintainers": 500}},
    "evals.jsonl": [{"suite": "retrieval", "metric": "recall_at_5", "value": 0.9, "n": 40,
                     "dataset": "retrieval_queries@v1"}],
    "load_stage_b.json": [{"rps_target": 1, "p50_ms": 1500.0, "p95_ms": 3000.0, "ttft_p95_ms": 3100.0,
                           "error_rate": 0.0, "own_429_rate": 0.0, "tokens_per_min": 200000}],
    "drill.json": {"availability": 1.0, "fallback_share": 0.5, "mttd_s": 30, "mitigated_s": 90, "mttr_s": 330},
    "slo.json": {"slos": [{"name": "availability", "target": 0.995, "actual": 0.999, "budget_left": 0.8}],
                 "cost": {"ask": {"mean": 0.0004, "p50": 0.0005, "p95": 0.0009, "cache_hit": 0.3}}},
    "known_failures.json": [{"failure": "cites a tenant runbook the online check doesn't know", "count": 7,
                             "issue": "#12"}],
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="?", default="results")
    ap.add_argument("--gate", help="eval_thresholds.toml: exit 1 if any floor is missed")
    ap.add_argument("--sample", action="store_true")
    a = ap.parse_args()
    if a.gate:
        problems = gate_evals(Path(a.results), Path(a.gate))
        print("\n".join(problems) or "all eval floors met")
        sys.exit(1 if problems else 0)
    d = Path(tempfile.mkdtemp()) if a.sample else Path(a.results)
    for name, data in (SAMPLE.items() if a.sample else []):
        lines = [json.dumps(x) for x in data] if name.endswith(".jsonl") else [json.dumps(data)]
        (d / name).write_text("\n".join(lines))
    print(build_readme(d))
