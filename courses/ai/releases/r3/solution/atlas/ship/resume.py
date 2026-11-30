# atlas/ship/resume.py: proof 1, a kill -9 mid-effect, then a resume with zero duplicate comments.
# Run from the project root: python -m atlas.ship.resume [--no-key] [--crash=before]
# Install: nothing new (see pyproject.toml) · Env: ORBIT_DATA, ATLAS_LIVE=1 for the real model · Services: none
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Callable

from atlas.tools import MockTracker

KeyFn = Callable[[int, str], str]


def stable_key(issue_id: int, body: str) -> str:  # same comment -> same key, in every process
    return hashlib.sha256(f"{issue_id}\n{body}".encode()).hexdigest()[:16]


def random_key(issue_id: int, body: str) -> str:  # the --no-key demo's bug: a new key per attempt
    return uuid.uuid4().hex[:16]


class KeyedTracker(MockTracker):
    """Built on Day 54: the comment carries its key, so a retry can find the first attempt."""

    def __init__(self, path: str | Path, key_fn: KeyFn = stable_key) -> None:
        super().__init__(path)
        self.key_fn = key_fn

    def post_comment(self, issue_id: int, body: str) -> dict:
        marker = f"<!-- atlas-key:{self.key_fn(issue_id, body)} -->"  # stored, not rendered
        if prior := next((a for a in self.actions() if marker in a.get("body", "")), None):
            return {**prior, "deduplicated": True}  # it already landed: don't post it again
        return super().post_comment(issue_id, f"{body}\n\n{marker}")


class CrashingTracker(KeyedTracker):
    """Dies like kill -9 around its first write. os._exit skips finally blocks, atexit and flushes."""

    def __init__(self, path: str | Path, key_fn: KeyFn = stable_key, crash: str = "after") -> None:
        super().__init__(path, key_fn)
        self.crash = crash  # "after": the comment is out, the ledger never hears; "before": nothing is out

    def _write(self, action: dict) -> dict:
        if self.crash == "before":
            os._exit(137)  # 137 = 128 + SIGKILL (9) on Linux/macOS; on Windows it is only an exit code
        result = super()._write(action)
        if self.crash == "after":
            os._exit(137)
        return result  # any other value: a tracker that doesn't crash


def approve_all(state: dict) -> dict:  # this demo isolates durability; approvals.py adds the person
    return {"decisions": [{"action": "approve"} for _ in state.get("proposed", [])]}


def child(run_dir: str, issue_id: str, keyed: str, crash: str, phase: str) -> None:
    from atlas.investigate import investigate
    from atlas.llm import ScriptedChatModel
    key_fn = stable_key if keyed == "1" else random_key
    log = f"{run_dir}/tracker.jsonl"
    tracker = CrashingTracker(log, key_fn, crash) if phase == "start" else KeyedTracker(log, key_fn)
    llm = None if os.environ.get("ATLAS_LIVE") == "1" else ScriptedChatModel()  # None = live (~$0.01)
    investigate(int(issue_id), "demo-1", db_path=f"{run_dir}/checkpoints.sqlite", llm=llm,
                tracker=tracker, approval_node=approve_all)


def _snapshot(run_dir: Path, thread_id: str) -> tuple[int, tuple]:
    from atlas.graph import build_investigator_graph
    from atlas.investigate import make_checkpointer, thread_config
    from atlas.llm import ScriptedChatModel  # reading state makes no model call
    app = build_investigator_graph(checkpointer=make_checkpointer(run_dir / "checkpoints.sqlite"),
                                   llm=ScriptedChatModel())
    cfg = thread_config(thread_id, 50)
    return len(list(app.get_state_history(cfg))), app.get_state(cfg).next


def crash_and_resume(issue_id: int = 22, *, keyed: bool = True, crash: str = "after",
                     run_dir: str | Path = ".atlas/crash_demo") -> dict:
    run_dir = Path(run_dir)
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    env = {**os.environ, "ATLAS_LEDGER": str(run_dir / "effects.sqlite")}  # a fresh ledger per demo
    cmd = [sys.executable, "-m", "atlas.ship.resume", "child", str(run_dir), str(issue_id),
           "1" if keyed else "0", crash]
    died = subprocess.run(cmd + ["start"], env=env).returncode
    ckpt_before, next_before = _snapshot(run_dir, "demo-1")
    subprocess.run(cmd + ["resume"], env=env, check=True)  # same thread_id: continue, don't restart
    ckpt_after, next_after = _snapshot(run_dir, "demo-1")
    comments = [a for a in MockTracker(run_dir / "tracker.jsonl").actions() if a["action"] == "post_comment"]
    report = {"issue_id": issue_id, "keyed": keyed, "crash": crash, "exit_code": died,
              "next_before": list(next_before), "checkpoints": [ckpt_before, ckpt_after],
              "finished": not next_after, "comments": len(comments), "duplicates": max(0, len(comments) - 1)}
    print(f"killed (exit {died}) at next={next_before} · resumed thread demo-1 · checkpoints "
          f"{ckpt_before} -> {ckpt_after} · comments={len(comments)} · duplicates={report['duplicates']}")
    return report


if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]:
        child(*sys.argv[2:])
    else:
        out = crash_and_resume(keyed="--no-key" not in sys.argv,
                               crash="before" if "--crash=before" in sys.argv else "after")
        Path("reports").mkdir(exist_ok=True)
        Path("reports/crash_resume.json").write_text(json.dumps(out, indent=2))
