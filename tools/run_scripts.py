#!/usr/bin/env python3
"""
Extract a lesson's stitched scripts and run every one that needs no API key or network service.

Usage:
    python3 tools/run_scripts.py <lesson.md> [--python=PATH] [--timeout=SECONDS] [--fig-dir=DIR]

- Extracts each script_id group (via lesson_check.py --extract) into /tmp/run_scripts/<course>/<Day_NNN>/.
- A v3 block marked `# run: runs` must print exactly the text block shown after it (LESSON_STANDARD §5);
  `# run: runs · exits 1` declares a block that fails on purpose (a CI gate), so exit 1 is its pass;
  a mismatch, or `Output pending` on such a block, is a failure.
- Runs EVERY script. Failures caused only by a missing API key or an unavailable service
  (Postgres/Redis/Docker/Ollama, network) are reported as "needs key/service", not as failures.
  Introspect the SDK calls in those scripts instead.
- Sets the course's environment (tools/courses.py course_env): its dataset env var (ORBIT_DATA for the
  AI course, ML_DATA for the ML course) and, for the ML course, a headless matplotlib backend.
  A timeout is reported separately: servers are supposed to keep running.
- --fig-dir=DIR sets ML_FIG_DIR, where ML lesson scripts save their charts (tools/figures.py uses it).
- The interpreter is the course's verification venv if it exists (.restructure/<course>/venv for the ML
  course, .restructure/v2/venv for the AI course), else the current Python; --python overrides.
Exit code is 1 if any runnable script fails.
"""
from __future__ import annotations

import fcntl
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from courses import ROOT, course_env, course_of
# Failures caused only by the missing API key / unreachable service are reported separately.
NEEDS_ENV_RE = re.compile(r"OPENAI_API_KEY|ANTHROPIC_API_KEY|api_key|Missing credentials|AuthenticationError|"
                          r"LMNotConfiguredError|APIConnectionError|Connection refused|ConnectionRefusedError|"
                          r"could not connect to server|Name or service not known|nodename nor servname|"
                          r"password authentication failed|connection failed: connection to server|"
                          r"Error 61 connecting|Cannot connect to the Docker daemon|DockerException|Failed to connect to Ollama|Docker isn't reachable|ConnectError|All connection attempts failed|"
                          r"No module named '(?:sentence_transformers|torch|transformers|vllm|unsloth|presidio_analyzer|spacy)'")
API_RE = re.compile(r"OpenAI\(|AsyncOpenAI\(|client\.responses|Anthropic\(|AsyncAnthropic\(")


PENDING = "Output pending: filled from a recorded run."


def shown_outputs(text: str) -> dict[str, str]:
    """For each v3 block marked `# run: runs` (LESSON_STANDARD §5: no key, no service), the text block that
    follows it: the output the lesson shows, which must be what the script really prints."""
    from lesson_check import SCRIPT_ID_RE, blocks
    bl, _ = blocks(text)
    shown = {}
    for i, (lang, _start, code) in enumerate(bl):
        lines = [l.strip() for l in code.splitlines() if l.strip()]
        if lang not in ("python", "py") or len(lines) < 2 or not re.match(r"^# run: runs\b", lines[1]):
            continue
        m = SCRIPT_ID_RE.match(lines[0])
        nxt = bl[i + 1] if i + 1 < len(bl) else None
        if m and nxt and nxt[0] == "text":
            shown[m.group(1)] = nxt[2]
    return shown


def expected_exits(text: str) -> dict[str, int]:
    """script_id → the exit code its run line declares (`# run: runs · exits 1`), for a block that
    shows a gate or check failing on purpose. Blocks without one must exit 0."""
    found = {}
    for sid, code in re.findall(r"^# script_id: (\S+)\n# run: runs\b[^\n]*· exits (\d+)\b", text, re.M):
        found[sid] = int(code)
    return found


def output_mismatch(got: str, shown: str) -> str | None:
    """None if the script printed what the lesson shows (trailing spaces and blank edges ignored)."""
    norm = lambda t: [l.rstrip() for l in t.strip("\n").splitlines()]
    want, have = norm(shown), norm(got)
    if want == [PENDING]:
        return "a `runs` block shows `Output pending`; paste its real output (LESSON_STANDARD §5)"
    if want == have:
        return None
    for k, (a, b) in enumerate(zip(have, want), 1):
        if a != b:
            return f"output differs from the lesson at line {k}: printed {a[:60]!r}, shown {b[:60]!r}"
    return f"output has {len(have)} lines, the lesson shows {len(want)}"


def main(argv: list[str]) -> int:
    """Run one lesson's scripts. Concurrent runs of the same lesson take turns (a lock per lesson),
    because they share its extraction folder."""
    args = [a for a in argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    lesson = Path(args[0]).resolve()
    course = course_of(lesson)
    venv = ROOT / ".restructure" / ("v2" if not course or course.id == "ai" else course.id) / "venv/bin/python"
    py = next((a.split("=", 1)[1] for a in argv if a.startswith("--python=")),
              str(venv) if venv.exists() else sys.executable)
    fig_dir = next((a.split("=", 1)[1] for a in argv if a.startswith("--fig-dir=")), None)
    tmo = int(next((a.split("=", 1)[1] for a in argv if a.startswith("--timeout=")), "120"))
    tag = (re.search(r"Day_\d{3}", str(lesson)) or re.search(r"[^/]+(?=\.md$)", str(lesson))).group(0)
    out = Path("/tmp/run_scripts") / (course.id if course else "_") / tag
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = open(out.parent / f"{tag}.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)   # released when the process exits
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run([sys.executable, str(ROOT / "tools/lesson_check.py"), str(lesson), "--no-template",
                    "--quiet", f"--extract={out}"], capture_output=True, text=True)
    env = dict(os.environ, **(course_env(course) if course else {}))
    if fig_dir:
        env["ML_FIG_DIR"] = str(Path(fig_dir).resolve())
    ok, failed, timed, api = [], [], [], []
    expected = shown_outputs(lesson.read_text(encoding="utf-8"))   # v3 `# run: runs` blocks → their text block
    exits = expected_exits(lesson.read_text(encoding="utf-8"))     # `· exits N`: a declared non-zero exit
    # Run in DOCUMENT order (first appearance of each script_id), the order a learner follows;
    # later scripts often read files that earlier ones wrote (e.g. runs/cases.jsonl).
    order = []
    for sid in re.findall(r"^# script_id: (\S+)", lesson.read_text(encoding="utf-8"), re.M):
        if sid not in order:
            order.append(sid)
    rank = {sid: i for i, sid in enumerate(order)}
    scripts = sorted(out.rglob("*.py"),
                     key=lambda p: rank.get(str(p.relative_to(out).with_suffix("")), len(rank)))
    src = {s: s.read_text(encoding="utf-8") for s in scripts}
    # API-calling = builds a client itself, or imports a lesson-local module that does (transitively).
    api_set = {s for s in scripts if API_RE.search(src[s])}
    grew = True
    while grew:
        stems = "|".join(re.escape(s.stem) for s in api_set)
        imp = re.compile(rf"^\s*(?:from|import)\s+(?:{stems})\b", re.M) if stems else None
        new = {s for s in scripts if s not in api_set and imp and imp.search(src[s])}
        api_set |= new
        grew = bool(new)
    # Run EVERY script. A script that needs a key or service fails fast without one, and its
    # error text is matched by NEEDS_ENV_RE ("needs key/service"). api_set is informational only.
    for s in scripts:
        try:
            # Run from the lesson's project root (out/<day_prefix>/) so multi-file
            # script_ids like day_042_x/atlas/rag import each other as `atlas.rag`.
            base = out / s.relative_to(out).parts[0]
            run_env = dict(env, PYTHONPATH=f"{base}{os.pathsep}{s.parent}")
            # New session so a timed-out server (and anything it spawned) is killed as a group,
            # instead of being orphaned and holding a port for later runs.
            proc = subprocess.Popen([py, str(s)], cwd=base, env=run_env, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                                    start_new_session=True)
            try:
                out_s, err_s = proc.communicate(timeout=tmo)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
                raise
            r = subprocess.CompletedProcess(proc.args, proc.returncode, out_s, err_s)
            sid = str(s.relative_to(out).with_suffix(""))
            want_rc = exits.get(sid, 0)
            if r.returncode == want_rc and sid in expected:
                problem = output_mismatch(r.stdout, expected[sid])
                if problem:
                    failed.append(f"{s.name}: {problem}")
                    continue
            if r.returncode == want_rc:
                ok.append(s.name + (f" (exit {want_rc}, as declared)" if want_rc else ""))
            elif want_rc:
                failed.append(f"{s.name}: exited {r.returncode}, but its run line declares `exits {want_rc}`")
            else:
                last = (r.stderr.strip().splitlines() or ["(no stderr)"])[-1][:200]
                if NEEDS_ENV_RE.search(r.stderr):
                    api.append(f"{s.name} (needs key/service: {last[:80]})")
                else:
                    failed.append(f"{s.name}: {last}")
        except subprocess.TimeoutExpired:
            timed.append(s.name)
    print(f"extracted to {out}")
    print(f"ran OK ({len(ok)}): {', '.join(ok) or '-'}")
    for f in failed:
        print(f"FAILED: {f}")
    if timed:
        print(f"timed out after {tmo}s (expected only for servers): {', '.join(timed)}")
    print(f"API-calling, not run (introspect their SDK calls) ({len(api)}): {', '.join(api) or '-'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
