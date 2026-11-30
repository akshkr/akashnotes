#!/usr/bin/env python3
"""
Build and check a course's capstone release folders (`courses/<id>/releases/r<N>/`).

Usage:
    python3 tools/releases.py starters [--course=<id>] [--release=r1]   # (re)write starter/ from solution/
    python3 tools/releases.py check    [--course=<id>] [--release=r1] [--python=PATH]

Each release folder holds:
- `solution/`: the complete, tested project (the source of truth; edit only this).
- `starter/`: generated from `solution/`. The functions listed in `release.toml` keep their signature and
  docstring, and their body becomes `raise NotImplementedError(...)`.
- `release.toml`: the release's name, its day, and the `[[todo]]` functions to empty.
- `README.md`: numbers first, then how to run it and what the starter asks for.

`check` fails if:
- a starter is out of date (run `starters`);
- any solution test fails;
- a starter's tests pass, or fail for any reason other than NotImplementedError (an import error, say).

Tests run on a temporary copy of each project, so the repo stays clean. The interpreter is the course's
verification venv if it exists (`.restructure/v2/venv` for the AI course), else the current Python.
"""
from __future__ import annotations

import ast
import filecmp
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from courses import ROOT, course_env, select

IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "uv.lock", "logs", "out",
                                "reports", ".atlas", "runs", "snapshots", ".cache", ".gradio", "results",
                                ".env", "*.pyc", ".DS_Store")
VENVS = {"ai": ROOT / ".restructure/v2/venv/bin/python"}


def releases(course, only: str | None) -> list[Path]:
    root = course.root / "releases"
    found = sorted(p for p in root.glob("r*") if (p / "release.toml").exists()) if root.exists() else []
    return [p for p in found if only is None or p.name == only]


def empty_function(src: str, qualname: str, hint: str) -> str:
    """Replace the body of `qualname` (`func` or `Class.method`) with its docstring + NotImplementedError."""
    tree = ast.parse(src)
    parts, nodes = qualname.split("."), tree.body
    node = None
    for i, name in enumerate(parts):
        node = next((n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                     and n.name == name), None)
        if node is None:
            raise SystemExit(f"  {qualname}: not found")
        nodes = node.body
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        raise SystemExit(f"  {qualname}: not a function")
    lines = src.splitlines(keepends=True)
    body = node.body
    has_doc = isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
        and isinstance(body[0].value.value, str)
    first = body[1] if has_doc and len(body) > 1 else (None if has_doc else body[0])
    indent = " " * body[0].col_offset
    hint_lines = hint.strip().splitlines()
    stub = [f"{indent}# TODO: {hint_lines[0]}\n"] + [f"{indent}#       {line}\n" for line in hint_lines[1:]]
    stub.append(f'{indent}raise NotImplementedError("starter: write {qualname}()")\n')
    if first is None:                       # docstring only: add the stub after it
        cut = body[0].end_lineno
        return "".join(lines[:cut] + stub + lines[cut:])
    start = first.lineno - 1               # comments before the first statement stay
    return "".join(lines[:start] + stub + lines[node.end_lineno:])


def build_starter(rel: Path, dest: Path) -> None:
    meta = tomllib.loads((rel / "release.toml").read_text(encoding="utf-8"))
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(rel / "solution", dest, ignore=IGNORE)
    for todo in meta.get("todo", []):
        path = dest / todo["file"]
        path.write_text(empty_function(path.read_text(encoding="utf-8"), todo["function"], todo["hint"]),
                        encoding="utf-8")


def same_tree(a: Path, b: Path) -> list[str]:
    """Relative paths that differ between two trees (ignoring caches)."""
    diffs = []
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__", ".pytest_cache", ".venv", "uv.lock", "logs", "out",
                                       "reports", ".atlas", "runs", "snapshots", ".cache", ".gradio", "results",
                                       ".env", ".DS_Store"])
    def walk(c, prefix=""):
        diffs.extend(prefix + n for n in c.left_only + c.right_only + c.diff_files)
        for name, sub in c.subdirs.items():
            walk(sub, f"{prefix}{name}/")
    walk(cmp)
    return diffs


def run_pytest(project: Path, python: str, env: dict) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / project.name
        shutil.copytree(project, work, ignore=IGNORE)
        return subprocess.run([python, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider"], cwd=work,
                              env=env, capture_output=True, text=True, timeout=900)


def check(rel: Path, python: str, env: dict) -> list[str]:
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "starter"
        build_starter(rel, fresh)
        if not (rel / "starter").exists():
            problems.append("starter/ is missing: run `python3 tools/releases.py starters`")
        elif diffs := same_tree(fresh, rel / "starter"):
            problems.append(f"starter/ is out of date ({', '.join(diffs[:5])}): run `python3 tools/releases.py starters`")
    sol = run_pytest(rel / "solution", python, env)
    tail = (sol.stdout.strip().splitlines() or [""])[-1]
    if sol.returncode != 0:
        problems.append(f"solution tests fail: {tail}\n{sol.stdout[-1500:]}{sol.stderr[-500:]}")
    else:
        print(f"  solution: {tail}")
    if (rel / "starter").exists():
        st = run_pytest(rel / "starter", python, env)
        failed = [l for l in st.stdout.splitlines() if l.startswith(("FAILED", "ERROR"))]
        bad = [l for l in failed if not l.startswith("FAILED") or "NotImplementedError" not in l]
        stail = (st.stdout.strip().splitlines() or [""])[-1]
        if st.returncode == 0:
            problems.append("starter tests pass: the emptied functions aren't tested")
        elif st.returncode != 1 or bad or not failed:
            problems.append("starter tests fail for the wrong reason:\n  " + "\n  ".join(bad or [stail])
                            + f"\n{st.stdout[-1500:]}{st.stderr[-500:]}")
        else:
            print(f"  starter:  {stail} (all NotImplementedError)")
    return problems


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv and not argv[0].startswith("--") else "check"
    only = next((a.split("=", 1)[1] for a in argv if a.startswith("--release=")), None)
    py_arg = next((a.split("=", 1)[1] for a in argv if a.startswith("--python=")), None)
    status = 0
    for course in select([a for a in argv if a.startswith("--course=")]):
        for rel in releases(course, only):
            print(f"== {course.id} {rel.name}")
            if cmd == "starters":
                build_starter(rel, rel / "starter")
                print("  starter/ written")
                continue
            python = py_arg or (str(VENVS[course.id]) if course.id in VENVS and VENVS[course.id].exists()
                                else sys.executable)
            env = {**os.environ, **course_env(course), "PYTHONDONTWRITEBYTECODE": "1", "COLUMNS": "400"}
            env.pop("OPENAI_API_KEY", None)          # release tests never call a model
            for p in check(rel, python, env):
                print("  FAIL: " + p)
                status = 1
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
