#!/usr/bin/env python3
"""
Check (or regenerate) the charts an ML lesson shows, so they never drift from the lesson's code.

Usage:
    python3 tools/figures.py <lesson.md>            # check: exit 1 if a chart is missing or stale
    python3 tools/figures.py <lesson.md> --write    # regenerate: copy the scripts' charts into figures/

How it works:
- A lesson shows a chart with a relative image link, `![alt](figures/<name>.png)`.
- Its scripts save charts into ML_FIG_DIR (default `figures/`), e.g.
      FIG_DIR = Path(os.environ.get("ML_FIG_DIR", "figures")); FIG_DIR.mkdir(exist_ok=True)
      fig.savefig(FIG_DIR / "<name>.png", dpi=120)
- This tool runs the lesson's scripts (tools/run_scripts.py --fig-dir=<tmp>) and compares every chart the
  lesson links against the freshly generated one with matplotlib's image comparison (RMS tolerance TOL),
  so tiny anti-aliasing differences pass and real changes fail.

Check mode fails when a linked chart: isn't in the lesson's figures/ folder, wasn't produced by any script,
or differs from the regenerated image. Charts in figures/ that the lesson never links are reported as unused.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from courses import ROOT, course_of

IMG_RE = re.compile(r"!\[[^\]]*\]\((figures/[^)\s]+\.png)\)")
TOL = 2.0  # RMS difference (0-255 scale) that still counts as the same chart


def compare(expected: Path, actual: Path) -> str | None:
    """None when the images match within TOL, else a short reason. Uses the course venv's matplotlib."""
    py = ROOT / ".restructure/ml/venv/bin/python"
    code = ("import sys; from matplotlib.testing.compare import compare_images as c; "
            "r = c(sys.argv[1], sys.argv[2], tol=float(sys.argv[3]), in_decorator=True); "
            "print('' if r is None else 'rms=%.2f' % r['rms'])")
    out = subprocess.run([str(py if py.exists() else sys.executable), "-c", code, str(expected), str(actual), str(TOL)],
                         capture_output=True, text=True)
    if out.returncode:
        return (out.stderr.strip().splitlines() or ["comparison failed"])[-1][:160]
    return out.stdout.strip() or None


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    lesson = Path(args[0]).resolve()
    write = "--write" in argv
    course = course_of(lesson)
    if not course or course.id != "ml":
        print(f"{lesson}: not an ML lesson; nothing to check")
        return 0
    linked = sorted(set(IMG_RE.findall(lesson.read_text(encoding="utf-8"))))
    fig_dir = lesson.parent / "figures"
    with tempfile.TemporaryDirectory() as td:
        gen = Path(td) / "figures"
        gen.mkdir()
        run = subprocess.run([sys.executable, str(ROOT / "tools/run_scripts.py"), str(lesson), f"--fig-dir={gen}"],
                             capture_output=True, text=True)
        if run.returncode:
            print(run.stdout[-1500:])
            print("scripts failed; fix them before checking charts")
            return 1
        if "timed out after" in run.stdout:
            print(run.stdout[-800:])
            print("a script timed out, so its charts may be missing; rerun when the machine is less busy")
            return 1
        made = {p.name: p for p in gen.glob("*.png")}
        problems = []
        if write:
            fig_dir.mkdir(exist_ok=True)
        for rel in linked:
            name = Path(rel).name
            committed = lesson.parent / rel
            if name not in made:
                problems.append(f"{rel}: no script saves {name} (save it to ML_FIG_DIR)")
                continue
            if write:
                shutil.copyfile(made[name], committed)
                print(f"wrote {committed.relative_to(ROOT)}")
                continue
            if not committed.exists():
                problems.append(f"{rel}: missing from the lesson folder (run with --write)")
                continue
            diff = compare(committed, made[name])
            if diff:
                problems.append(f"{rel}: stale, the scripts now draw it differently ({diff}); run with --write")
        unused = sorted(p.name for p in fig_dir.glob("*.png") if f"figures/{p.name}" not in linked) if fig_dir.exists() else []
    for u in unused:
        print(f"unused chart (not linked from the lesson): figures/{u}")
    for pr in problems:
        print(f"ERROR: {pr}")
    print(f"{len(linked)} chart(s) linked; {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
