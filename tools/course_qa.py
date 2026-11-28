#!/usr/bin/env python3
"""
Course-wide structural QA (deterministic; no LLM, no network), for every live course in courses.json.

Usage:  python3 tools/course_qa.py [--course=<id>] [--digests=DIR]

Checks, per course:
  - every relative markdown link in every lesson and primer resolves (reports broken ones,
    separating links to lessons not written yet, by the course's day_map.json, from wrong paths)
  - every relative link stays inside its course folder (the site can't follow it out)
  - each lesson's "What's Next" links to the next day (the course's last day is exempt)
  - each lesson's At a Glance prerequisites link to earlier days only (no forward prereqs)
--digests=DIR also writes one compact digest per lesson (title, At a Glance, H2 outline,
Key Takeaways, What's Next, script ids) for cheap flow review, under DIR/<course id>/.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from courses import ROOT, Course, select

LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s#]+)(#[^)\s]*)?\)")


def section(text: str, title_rx: str) -> str:
    m = re.search(rf"^## +{title_rx}.*?$(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else ""


def strip_code(text: str) -> str:
    out, inb = [], False
    for ln in text.splitlines():
        if ln.startswith("```"):
            inb = not inb
            continue
        if not inb:
            out.append(re.sub(r"`[^`]*`", "", ln))   # links inside inline code are not links
    return "\n".join(out)


def main(argv: list[str]) -> int:
    dig_root = next((Path(a.split("=", 1)[1]) for a in argv if a.startswith("--digests=")), None)
    failed = 0
    for course in select(argv):
        print(f"== {course.id}: {course.title} ({course.root.relative_to(ROOT)})")
        failed |= check_course(course, dig_root / course.id if dig_root else None)
    return failed


def check_course(course: Course, dig: Path | None) -> int:
    day_map = course.day_map()
    dm_path = lambda d: course.root / d["path"]
    path_to_day = {str(dm_path(d).resolve()): n for n, d in day_map.items()}
    syl = course.root / "SYLLABUS.md"   # primers the syllabus plans (`Appendix_Primers/A01_….md`) count as not written yet
    planned = {str((course.root / m).resolve()) for m in re.findall(r"`(Appendix_Primers/A\d+[a-z]?_\w+\.md)`",
               syl.read_text(encoding="utf-8"))} if syl.exists() else set()
    last_day = max(day_map, default=0)
    files = course.lessons() + course.primers()
    broken, pending, outside, next_bad, fwd = [], [], [], [], []
    for f in files:
        text = strip_code(f.read_text(encoding="utf-8"))
        m = re.search(r"Day_(\d{3})_", str(f))
        day = int(m.group(1)) if m else None
        for mm in LINK_RE.finditer(text):
            tgt = mm.group(2)
            if tgt.startswith(("http://", "https://", "mailto:")):
                continue
            p = (f.parent / tgt).resolve()
            if p != course.root and course.root not in p.parents:
                outside.append(f"{f.relative_to(ROOT)} -> {tgt}")
                continue
            if p.exists():
                continue
            (pending if str(p) in path_to_day or str(p) in planned else broken).append(f"{f.relative_to(ROOT)} -> {tgt}")
        if day and day_map:
            nxt = section(text, r"(?:What.s )?Next\b")   # AI: "What's Next"; ML (v2): "Next"
            if day < last_day:
                want = str(dm_path(day_map[day + 1]).resolve())
                linked = {str((f.parent / t).resolve()) for _, t, _ in LINK_RE.findall(nxt)}
                if want not in linked:
                    next_bad.append(f"D{day:03d}: What's Next does not link Day {day + 1} ({day_map[day + 1]['slug']})")
            glance = section(text, r"At a Glance")
            pre = next((ln for ln in glance.splitlines() if "Prerequisites" in ln), "")
            for _, t, _ in LINK_RE.findall(pre):
                n = path_to_day.get(str((f.parent / t).resolve()))
                if n and n >= day:
                    fwd.append(f"D{day:03d}: prerequisite links forward to Day {n}")
            if dig:
                dig.mkdir(parents=True, exist_ok=True)
                h1 = (re.search(r"^# (.+)$", text, re.M) or [None, "?"])[1]
                h2 = [h for h in re.findall(r"^## (.+)$", text, re.M)]
                sids = sorted(set(re.findall(r"# script_id: (\S+)", f.read_text(encoding="utf-8"))))
                (dig / f"D{day:03d}.md").write_text(
                    f"# D{day:03d} · {h1}\n## At a Glance\n{glance.strip()}\n## Outline\n" + "\n".join(f"- {h}" for h in h2)
                    + f"\n## Key Takeaways\n{section(text, r'Key Takeaways').strip()}\n## What's Next\n{nxt.strip()}\n"
                    + "## Scripts\n" + ", ".join(s.split('/', 1)[1] for s in sids) + "\n", encoding="utf-8")
    print(f"files: {len(files)}")
    print(f"broken relative links (wrong path): {len(broken)}")
    for b in broken:
        print("  BROKEN", b)
    print(f"links to lessons not written yet: {len(pending)}")
    print(f"links that leave the course folder: {len(outside)}")
    for b in outside:
        print("  OUTSIDE", b)
    print(f"What's Next problems: {len(next_bad)}")
    for b in next_bad:
        print("  NEXT", b)
    print(f"forward prerequisites: {len(fwd)}")
    for b in fwd:
        print("  FWD", b)
    return 1 if broken or outside or next_bad or fwd else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
