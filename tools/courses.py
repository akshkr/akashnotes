#!/usr/bin/env python3
"""
The courses in this repo, read from courses.json (shared by every tool in tools/).

Usage as a module:
    from courses import COURSES, ROOT, live_courses, course_of, select
Usage as a script:
    python3 tools/courses.py              # list the courses and their lesson counts
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Each course's dataset folder and the env var its lessons read it from (run_scripts.py sets it).
DATA_ENV = {"ai": ("ORBIT_DATA", "datasets/orbit"), "ml": ("ML_DATA", "datasets")}

# Fixed environment for running a course's scripts (headless charts for the ML course).
# The AI course's Redis-backed lessons read these URLs. Point them at a closed port, so run_scripts never writes
# into a developer's own Redis on localhost:6379; such blocks report "needs key/service" instead.
_NO_REDIS = "redis://127.0.0.1:1/0"
RUN_ENV = {"ml": {"MPLBACKEND": "Agg"},
           "ai": {"ATLAS_REDIS_URL": _NO_REDIS, "REDIS_URL": _NO_REDIS}}


def course_env(course: "Course") -> dict[str, str]:
    """The environment variables run_scripts.py sets for this course's scripts."""
    env = dict(RUN_ENV.get(course.id, {}))
    if course.id in DATA_ENV:
        var, rel = DATA_ENV[course.id]
        env[var] = str(course.root / rel)
    return env


@dataclass(frozen=True)
class Course:
    id: str
    code: str
    title: str
    root: Path          # absolute path of the course folder
    href: str
    status: str         # "live" | "soon"

    @property
    def day_map_path(self) -> Path:
        return self.root / "day_map.json"

    def day_map(self) -> dict[int, dict]:
        """day number -> entry; empty for a course without a day map yet."""
        if not self.day_map_path.exists():
            return {}
        return {d["day"]: d for d in json.loads(self.day_map_path.read_text(encoding="utf-8"))}

    def lessons(self) -> list[Path]:
        return sorted(self.root.glob("Phase_*/Day_*/*.md"))

    def primers(self) -> list[Path]:
        return sorted((self.root / "Appendix_Primers").glob("*.md"))


def _load() -> list[Course]:
    data = json.loads((ROOT / "courses.json").read_text(encoding="utf-8"))
    out = []
    for c in data["courses"]:
        root = (ROOT / c["root"]).resolve()
        if ROOT not in root.parents:
            raise SystemExit(f"courses.json: {c['id']}: root {c['root']!r} is outside the repo")
        out.append(Course(c["id"], c["code"], c["title"], root, c["href"], c.get("status", "soon")))
    return out


COURSES: list[Course] = _load()


def live_courses() -> list[Course]:
    return [c for c in COURSES if c.status == "live"]


def course_of(path: Path) -> Course | None:
    """The course whose folder holds `path`, or None."""
    p = Path(path).resolve()
    return next((c for c in COURSES if p == c.root or c.root in p.parents), None)


def select(argv: list[str]) -> list[Course]:
    """--course=<id> picks one course (any status); otherwise every live course."""
    want = next((a.split("=", 1)[1] for a in argv if a.startswith("--course=")), None)
    if want is None:
        return live_courses()
    hit = [c for c in COURSES if c.id == want]
    if not hit:
        raise SystemExit(f"unknown course {want!r}; courses.json has: {', '.join(c.id for c in COURSES)}")
    return hit


def problems() -> list[str]:
    """What the site would trip over: missing folders, live courses without lessons, repeated ids or hrefs."""
    out = []
    for field in ("id", "href"):
        vals = [getattr(c, field) for c in COURSES]
        out += [f"{field} {v!r} is used by more than one course" for v in sorted(set(vals)) if vals.count(v) > 1]
    for c in COURSES:
        if not c.root.is_dir():
            out.append(f"{c.id}: folder {c.root.relative_to(ROOT)} doesn't exist")
        elif c.status == "live" and not c.lessons():
            out.append(f"{c.id}: listed as live but has no Phase_*/Day_*/*.md lessons (the site build would fail)")
        elif c.status == "live" and not c.day_map_path.exists():
            out.append(f"{c.id}: listed as live but has no day_map.json")
    return out


if __name__ == "__main__":
    for c in COURSES:
        print(f"{c.id:4} {c.status:5} {len(c.lessons()):3} lessons  {c.root.relative_to(ROOT)}  {c.href}  {c.title}")
    errs = problems()
    for e in errs:
        print(f"ERROR: {e}")
    sys.exit(1 if errs else 0)
