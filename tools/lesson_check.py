#!/usr/bin/env python3
"""
Per-lesson quality gate for the v2 course (stdlib only; optional `mmdc` for diagrams).

Usage:
    python3 tools/lesson_check.py <lesson.md | dir> [--mermaid] [--online]
                                   [--links-final] [--no-template] [--quiet]
                                   [--extract=DIR]   # write each stitched script_id to DIR/<script_id>.py

Each course has its own profile (PROFILES below, picked by the lesson's folder via courses.json): the
AI course's template, deprecated-API list and budget are described here; the ML course swaps in its own
template (the "idea in one picture" callout, an Interview check on non-setup/project days), its
scikit-learn/PyTorch/pandas watch-list, a 1,800-2,500-word core (max 2,800) and 2 + 1 exercises.

AI v3: an AI lesson without "## At a Glance" is a rewritten (v3) lesson and gets check_ai3's rules instead of the
v2 template and budget: the sections for its day type (SYLLABUS.md "Type:"), 3–5 numbered steps, one runnable end
block with a `# run:` line and a text output, nothing runnable before it, a 2–3 question quiz, at most one Go deeper
block, one Watch out, no banned sections, meta phrases or LaTeX, and prose-only length (400–800; warn past 1,200;
HARD past 2,000). The end block warns past 60 lines or on lines over ~80 characters; it never fails on length.

Checks (HARD = non-zero exit, warn = printed only):
  HARD  fence parity: every ``` opener has a closer
  HARD  python: every block starts with `# script_id: day_NNN_<slug>/<name>` (or carries `# fragment`)
  HARD  python: script_id day prefix matches the lesson folder's day number
  HARD  python: each script_id group (blocks stitched in document order) parses
  HARD  python: a stitched script must not import a name from a "module" when that
        name is defined in the same stitched script (the old D018/D048 bug).
        Multi-file projects: give each file its own script_id whose last segment is
        the module name (…/schemas  <->  `from schemas import X`) — that is allowed.
  HARD  deprecated patterns inside code blocks (openai.ChatCompletion, PyPDF2, @validator,
        @app.on_event, gpt-4-vision-preview, budget_tokens, date-suffixed claude IDs, …)
  HARD  template sections present (skip with --no-template)
  HARD  --mermaid: every ```mermaid block renders with `mmdc`
  HARD  --links-final: every relative markdown link resolves to an existing file
  warn  relative links that don't resolve yet (lessons written in parallel)
  HARD  --online: every external http(s) link answers < 400 (HEAD, then GET)
  warn  exercises without a collapsible <details> solution
  --budget  enforce the v2 day budget (HARD with --budget, otherwise warnings):
        core prose (outside <details>) <= 3,300 words (target 2,000-3,000, ~2 h core path)
        "Go Deeper" prose (inside <details>, outside Exercises) <= 1,500 words
        body scripts (script_ids outside Exercises) <= 10 (target 7-8; more only if needed)
        exercises: <= 5 collapsible solutions (target 3 + 1 optional stretch); each solution script <= 60 lines
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import urllib.request
from pathlib import Path

FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)(?:[ \t]+\S[^`]*)?\s*$")   # an info string may follow: ```toy quiz
SCRIPT_ID_RE = re.compile(r"^#\s*script_id:\s*(\S+)\s*$")
DAY_DIR_RE = re.compile(r"Day_(\d{3})_")
LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

# Template sections (case-insensitive substring match on headings / callout).
TEMPLATE = [
    ("H1 title", re.compile(r"^# \S", re.M)),
    ("At a glance", re.compile(r"^#{2,3} .*at a glance", re.I | re.M)),
    ("Coming from Software Engineering? callout", re.compile(r"^> \*\*Coming from Software Engineering\?", re.M)),
    ("Common Pitfalls", re.compile(r"^#{2,3} .*common pitfalls", re.I | re.M)),
    ("Key Takeaways", re.compile(r"^#{2,3} .*key takeaways", re.I | re.M)),
    ("Quick Reference", re.compile(r"^#{2,3} .*quick reference", re.I | re.M)),
    ("Exercises", re.compile(r"^#{2,3} .*exercises", re.I | re.M)),
    ("References", re.compile(r"^#{2,3} .*(references|further reading)", re.I | re.M)),
    ("What's Next", re.compile(r"^#{2,3} .*what.s next", re.I | re.M)),
]

# Deprecated / forbidden patterns inside CODE blocks (prose may mention them as warnings).
DEPRECATED = [
    (re.compile(r"openai\.ChatCompletion\b"), "module-level openai.ChatCompletion (SDK v0) — use client.chat.completions / client.responses"),
    (re.compile(r"openai\.Completion\b"), "legacy openai.Completion"),
    (re.compile(r"gpt-4-vision-preview"), "gpt-4-vision-preview is retired"),
    (re.compile(r"\bPyPDF2\b"), "PyPDF2 is unmaintained — use pypdf"),
    (re.compile(r"@validator\("), "Pydantic v1 @validator — use @field_validator"),
    (re.compile(r"@root_validator"), "Pydantic v1 @root_validator — use @model_validator"),
    (re.compile(r"@app\.on_event\("), "FastAPI @app.on_event — use lifespan"),
    (re.compile(r"budget_tokens"), "budget_tokens thinking — course uses adaptive thinking / effort"),
    (re.compile(r"claude-[a-z0-9.-]+-20\d{6}"), "date-suffixed Claude model ID — use the bare alias"),
    (re.compile(r"text-davinci|gpt-3\.5-turbo-instruct"), "legacy completion model"),
    (re.compile(r"from langchain\.agents import .*AgentExecutor"), "legacy LangChain AgentExecutor"),
    (re.compile(r"\./main -m|\bconvert\.py\b"), "old llama.cpp binary names"),
]

# The ML course (courses/ml): its own anatomy (STYLE_GUIDE §2 there, v2: short lessons with playgrounds) and
# API watch-list, each entry verified against the pinned libraries in courses/ml/REFERENCE.md.
ML_TEMPLATE = [
    ("H1 title", re.compile(r"^# \S", re.M)),
    ("The idea", re.compile(r"^## The idea\s*$", re.I | re.M)),
    ("In code", re.compile(r"^## In code\s*$", re.I | re.M)),
    ("Quick check", re.compile(r"^## Quick check\s*$", re.I | re.M)),
    ("Next", re.compile(r"^## Next\s*$", re.I | re.M)),
]
# Required on every ML day except setup and project days (folders named *setup* or *project*).
ML_CONCEPT = [
    ("A tiny example", re.compile(r"^## A tiny example\s*$", re.I | re.M)),
    ("Try it", re.compile(r"^## Try it\s*$", re.I | re.M)),
]
# The playgrounds the site renders (ai-blog components/lesson/toys.ts, `ToyName`), shared by every course.
# The full list and each one's settings: docs/PLAYGROUNDS.md (the contract between writers and the blog).
TOYS = {"tokenizer", "bpe", "cost", "line-fit", "sigmoid", "backprop", "quiz",
           "rule-filter", "correlation", "holdout", "weighted-sum", "gradient-descent", "poly-fit", "prep",
           "classify-2d", "margin", "kmeans", "pca", "tfidf", "bayes", "split", "ensemble", "permutation", "search",
           "minibatch", "softmax", "depth", "convolution", "layers", "embedding", "gridworld", "latency", "drift",
           "fairness", "capacity", "flow-stepper", "grounding"}
ML_TOYS = TOYS   # the old name, kept for anything that still imports it
ML_DEPRECATED = [
    (re.compile(r"squared\s*=\s*False"), "mean_squared_error(squared=False) is gone (scikit-learn 1.9) — use root_mean_squared_error"),
    (re.compile(r"OneHotEncoder\([^)]*\bsparse\s*="), "OneHotEncoder(sparse=) — use sparse_output="),
    (re.compile(r"multi_class\s*="), "LogisticRegression(multi_class=) was removed — multinomial is automatic"),
    (re.compile(r"LogisticRegression\([^)]*\bpenalty\s*="), "LogisticRegression(penalty=) is deprecated since 1.8 (removed in 1.10) — use l1_ratio and C"),
    (re.compile(r"\bpretrained\s*=\s*True"), "torchvision pretrained=True — use weights=<Model>_Weights.DEFAULT (⚠ verify when Phase 4 is written)"),
    (re.compile(r"\binplace\s*=\s*True"), "pandas inplace=True — reassign instead (Copy-on-Write habits, pandas 3)"),
    (re.compile(r"matplotlib\.use\("), "don't hard-code a matplotlib backend; the checks set MPLBACKEND"),
    (re.compile(r"@validator\("), "Pydantic v1 @validator — use @field_validator"),
    (re.compile(r"@app\.on_event\("), "FastAPI @app.on_event — use lifespan"),
]

# AI v3 (courses/ai on the ai-v3 branch): retired APIs and model IDs the v3 style guide bans in code (§4), on top of
# DEPRECATED. A line that labels the anti-pattern ("legacy", "don't", …) is skipped, as for every profile.
AI3_DEPRECATED = DEPRECATED + [
    (re.compile(r"[\"'](?:gpt-4o(?:-mini)?|gpt-4\.1(?:-mini|-nano)?|o3(?:-mini)?|whisper-1)[\"']"), "a retired model ID: read MODEL from REFERENCE.md (default gpt-6-luna)"),
    (re.compile(r"[\"']type[\"']\s*:\s*[\"']json_object[\"']"), "JSON mode: use structured outputs (responses.parse / text_format)"),
    (re.compile(r"\btype\s*=\s*[\"']messages[\"']"), "Gradio type=\"messages\" is gone in Gradio 6"),
    (re.compile(r"from ragas import evaluate|ragas\.evaluate\("), "ragas.evaluate() as the main path (deprecated)"),
    (re.compile(r"create_react_agent"), "langgraph.prebuilt.create_react_agent: use create_agent"),
    (re.compile(r"\bgptcache\b", re.I), "GPTCache (unmaintained)"),
    (re.compile(r"fine_tuning\.jobs"), "OpenAI fine-tuning jobs (not taught: closing)"),
    (re.compile(r"beta\.(?:assistants|threads)\b"), "the Assistants API (retired)"),
    (re.compile(r"client\.evals\."), "the OpenAI Evals platform (not taught)"),
]

PROFILES = {
    "ai": {"template": TEMPLATE, "deprecated": DEPRECATED, "core": (2000, 3000, 3300), "solutions": (4, 5), "concept": False},
    # An AI lesson without "## At a Glance" is a v3 lesson (LESSON_STANDARD §2.2); check_ai3 holds its rules.
    "ai3": {"template": [], "deprecated": AI3_DEPRECATED, "core": None, "solutions": None, "concept": False},
    # No word budget for ML (v2): each lesson is as long as its idea needs. Only the script count is capped.
    "ml": {"template": ML_TEMPLATE, "deprecated": ML_DEPRECATED, "core": None, "solutions": None, "concept": True},
}


def check_prices(text: str) -> list[str]:
    """ML lessons render $…$ as math, so an unescaped price pair ("$500 … $480") becomes a garbled formula.
    Flags an inline-math span, within one paragraph outside code, that reads like prose (two plain words) or
    starts with a price followed by text. Write prices as \\$500."""
    errs, para, in_code = [], [], False
    def scan(lines: list[str]) -> None:
        body = " ".join(lines)
        for m in re.finditer(r"(?<![\\$])\$(?!\$)([^$]+?)(?<![\\$])\$", body):
            inner = m.group(1)
            if "\\" in inner:
                continue                                   # LaTeX commands: real math
            if re.search(r"[A-Za-z]{3,}\s+[A-Za-z]{3,}", inner) or re.match(r"\d[\d,.]*\s+[A-Za-z]", inner):
                errs.append(f"math: '${inner[:40]}…$' reads like prose; escape prices as \\$ (e.g. \\$500)")
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
            scan(para); para = []
            continue
        if in_code:
            continue
        if line.strip():
            para.append(line)
        else:
            scan(para); para = []
    scan(para)
    return errs


def check_toys(text: str) -> list[str]:
    """Playground fences: a known name, valid JSON settings, one in "Try it" and a quiz in "Quick check"."""
    errs = []
    sections = {m.group(1).strip().lower(): m.start() for m in re.finditer(r"^## (.+)$", text, re.M)}
    def section_of(pos: int) -> str:
        best = ""
        for name, at in sections.items():
            if at <= pos and (not best or at > sections[best]):
                best = name
        return best
    found: dict[str, list[str]] = {}
    for m in re.finditer(r"^```toy[ \t]+(\S+)[^\n]*\n(.*?)^```\s*$", text, re.M | re.S):
        name, body = m.group(1), m.group(2).strip()
        if name not in TOYS:
            errs.append(f"playground: unknown toy '{name}' (known: {', '.join(sorted(TOYS))})")
            continue
        dupes: list[str] = []

        def no_dupes(pairs, dupes=dupes):
            keys = [k for k, _ in pairs]
            dupes.extend(sorted({k for k in keys if keys.count(k) > 1}))
            return dict(pairs)
        try:
            props = json.loads(body, object_pairs_hook=no_dupes) if body else {}
        except json.JSONDecodeError as e:
            errs.append(f"playground '{name}': settings aren't valid JSON ({e.msg}, line {e.lineno})")
            continue
        if dupes:
            errs.append(f"playground '{name}': duplicate setting(s) {', '.join(dupes)} (the last one silently wins)")
        if name == "quiz":
            qs = props.get("questions") if isinstance(props, dict) else None
            if not isinstance(qs, list) or not qs:
                errs.append("playground 'quiz': needs a non-empty 'questions' list")
            for i, q in enumerate(qs or [], 1):
                ok = isinstance(q, dict) and isinstance(q.get("options"), list) and isinstance(q.get("answer"), int) \
                    and 0 <= q["answer"] < len(q["options"]) and q.get("q") and q.get("why")
                if not ok:
                    errs.append(f"playground 'quiz': question {i} needs q, options, a valid 0-based answer, and why")
        found.setdefault(section_of(m.start()), []).append(name)
    return errs + [f"playground: '{where}' needs {what}" for where, what, ok in [
        ("Try it", "a playground", "try it" not in sections or any(t != "quiz" for t in found.get("try it", []))),
        ("Quick check", "a quiz playground", "quick check" not in sections or "quiz" in found.get("quick check", [])),
    ] if not ok]


def profile_for(path: Path) -> dict:
    """The rules for the course holding `path` (the AI course's for anything outside a course)."""
    try:
        from courses import course_of
        c = course_of(path)
    except Exception:  # noqa: BLE001 — a missing or broken courses.json falls back to the AI rules
        c = None
    return PROFILES.get(c.id if c else "ai", PROFILES["ai"])


# --------------------------------------------------------------------------- AI v3 lessons
# LESSON_STANDARD §2.2 (the AI structure and day types) and courses/ai/STYLE_GUIDE.md §2–§4. The v2 AI lessons keep
# the "ai" profile until each is rewritten; a lesson without "## At a Glance" gets these rules.
AT_A_GLANCE = re.compile(r"^#{2,3} .*at a glance", re.I | re.M)
AI3_ORDER = ["the big picture", "how it works", "how to decide", "what this release adds", "when to use it",
             "try it", "the code", "the numbers", "one example", "quick check", "next"]
AI3_TYPES = {   # day type (SYLLABUS.md "Type:") -> (required H2s, optional H2s)
    "concept": ({"the big picture", "how it works", "the code", "quick check", "next"}, {"when to use it", "try it"}),
    "decision": ({"the big picture", "how to decide", "the code", "quick check", "next"}, {"try it"}),
    "capstone": ({"the big picture", "what this release adds", "the code", "the numbers", "quick check", "next"}, set()),
    "career": ({"the big picture", "how it works", "one example", "quick check", "next"}, set()),
    "setup": ({"the big picture", "how it works", "the code", "quick check", "next"}, set()),
}
# LESSON_STANDARD §2.2 "Exceptions": exactly these. D60/D82: the end block isn't Python; D68: no code; D98: a career
# day with one code block (a kata) in "One example".
AI3_END_LANGS = {60: {"markdown", "md"}, 82: {"dockerfile"}}
AI3_NO_CODE_OK = {68}
AI3_CAREER_CODE_OK = {98}
RUN_LINE_RE = re.compile(r"^# run: (?:runs|needs key|needs service \([^)]+\)|needs GPU)(?: · \S.*)?$")
META_RE = re.compile(r"\b(?:in this lesson|in today's lesson|today you(?:'ll| will)|as we(?:'ve| have)? (?:saw|seen)|"
                     r"let's dive|in summary|to summari[sz]e|to recap|we'll cover|by the end of this)\b", re.I)
FILLER_RE = re.compile(r"\b(?:just|simply|obviously|trivial(?:ly)?|easy|easily)\b", re.I)
BANNED_H = re.compile(r"^(?:at a glance|common pitfalls|pitfalls|where we stop|key takeaways|takeaways|quick reference|"
                      r"exercises?|references|further reading|interview\b.*|summary|recap|what.s next|go deeper.*)$", re.I)
_DAY_TYPES: dict[Path, dict[int, str]] = {}


def ai3_day_type(path: Path, day: int) -> str | None:
    """The day's Type from its course's SYLLABUS.md (`- **Type:** concept · …`), or None."""
    root = next((p for p in path.resolve().parents if (p / "SYLLABUS.md").exists() and (p / "day_map.json").exists()),
                Path(__file__).resolve().parent.parent / "courses" / "ai")
    if root not in _DAY_TYPES:
        syl = (root / "SYLLABUS.md").read_text(encoding="utf-8") if (root / "SYLLABUS.md").exists() else ""
        _DAY_TYPES[root] = {int(d): t.lower() for d, t in re.findall(
            r"^### D(\d{3}) · .*?$\n- \*\*Type:\*\* ([A-Za-z]+)", syl, re.M)}
    return _DAY_TYPES[root].get(day)


def _words(s: str) -> int:
    return len(re.findall(r"\b\w+\b", s))


def check_ai3(path: Path, text: str, bl: list, day: int | None, budget: bool | None = None) -> tuple[list[str], list[str]]:
    hard, warn = [], []
    dtype = ai3_day_type(path, day) if day else None
    if dtype not in AI3_TYPES:
        warn.append(f"v3: no Type for day {day} in SYLLABUS.md; checked as a concept day")
        dtype = "concept"
    lines = text.splitlines()
    heads, in_code = [], False                      # (level, title, line) outside code fences
    for i, ln in enumerate(lines, 1):
        if ln.startswith("```"):
            in_code = not in_code
            continue
        m = None if in_code else re.match(r"^(#{1,3}) +(.+?)\s*$", ln)
        if m:
            heads.append((len(m.group(1)), m.group(2), i))
    h2 = [(t.strip(), i) for lvl, t, i in heads if lvl == 2]
    names = [t.lower() for t, _ in h2]
    pretty = lambda n: n[0].upper() + n[1:]
    # ---- sections: required, allowed, banned, order
    if sum(1 for lvl, _, _ in heads if lvl == 1) != 1:
        hard.append("v3: the lesson needs exactly one '# Title'")
    required, optional = AI3_TYPES[dtype]
    required = set(required) - ({"the code"} if day in AI3_NO_CODE_OK else set())
    allowed = required | optional | ({"the code"} if day in AI3_NO_CODE_OK else set())
    for lvl, t, i in heads:
        if lvl >= 2 and BANNED_H.match(t.strip()):
            hard.append(f"L{i}: v3: no '{t.strip()}' section in an AI lesson (LESSON_STANDARD §2.0)")
    for n in sorted(required - set(names), key=AI3_ORDER.index):
        hard.append(f"v3 {dtype} day: missing '## {pretty(n)}'")
    for (t, i), n in zip(h2, names):
        if n not in allowed and not BANNED_H.match(n):
            hard.append(f"L{i}: v3 {dtype} day: unexpected section '## {t}' (allowed: "
                        f"{', '.join(pretty(x) for x in sorted(allowed, key=AI3_ORDER.index))})")
    for n in sorted({n for n in names if names.count(n) > 1}):
        hard.append(f"v3: '## {pretty(n)}' appears more than once")
    known = [n for n in names if n in AI3_ORDER]
    if known != sorted(known, key=AI3_ORDER.index):
        hard.append("v3: sections out of order: " + " · ".join(pretty(n) for n in known))
    span = {}                                       # first occurrence of each H2 -> (heading line, last line)
    for k, (n, (_, i)) in enumerate(zip(names, h2)):
        span.setdefault(n, (i, h2[k + 1][1] - 1 if k + 1 < len(h2) else len(lines)))
    sec_text = lambda n: "\n".join(lines[span[n][0]:span[n][1]]) if n in span else ""
    in_sec = lambda n, ln: n in span and span[n][0] < ln <= span[n][1]
    prose = _strip_code(text)
    # ---- hook
    first_h2 = h2[0][1] if h2 else len(lines)
    h1 = next((i for lvl, _, i in heads if lvl == 1), 0)
    hook = " ".join(l for l in lines[h1:first_h2 - 1] if l.strip() and not l.startswith(("#", ">", "|", "<")))
    if not hook.strip():
        hard.append("v3: no hook: 1–3 sentences on the problem between the title and '## The big picture'")
    elif len(re.findall(r"[.!?](?:\s|$)", hook)) > 4:
        warn.append("v3: the hook runs past 4 sentences (target 1–3)")
    # ---- the big picture: one diagram; the SWE box at most once
    mermaids = [b for b in bl if b[0] == "mermaid"]
    if "the big picture" in span and not any(in_sec("the big picture", b[1]) for b in mermaids):
        (warn if dtype == "career" else hard).append("v3: '## The big picture' needs a diagram of the whole idea")
    swe = len(re.findall(r"^> \*\*Coming from Software Engineering\?", text, re.M))
    if swe > 1:
        hard.append(f"v3: {swe} 'Coming from Software Engineering?' boxes (at most one)")
    # ---- how it works: 3–5 numbered steps
    if "how it works" in span:
        steps = [(t, i) for lvl, t, i in heads if lvl == 3 and in_sec("how it works", i)]
        if not 3 <= len(steps) <= 5:
            (hard if dtype == "concept" else warn).append(f"v3: '## How it works' has {len(steps)} steps (3–5 '### N. …')")
        bad = [t for k, (t, _) in enumerate(steps, 1) if not re.match(rf"{k}\. \S", t)]
        if bad:
            (hard if dtype == "concept" else warn).append(f"v3: number the steps '### 1. …', '### 2. …' (not: {bad[0]!r})")
    # ---- code: one runnable end block; nothing runnable before it
    py = lambda b: b[0] in ("python", "py")
    frag = lambda b: "# fragment" in b[2]
    end_langs = AI3_END_LANGS.get(day, {"python", "py"})
    if "the code" in span:
        # A capstone's block is one function from its release folder (STYLE_GUIDE §5): it may be a `# fragment`,
        # as long as the section links the folder (`../../releases/rN/`), whose tests prove it.
        cap = dtype == "capstone"
        cands = [b for b in bl if in_sec("the code", b[1]) and b[0] in end_langs and (cap or not frag(b))]
        if len(cands) != 1 and day not in AI3_NO_CODE_OK:
            hard.append(f"v3: '## The code' needs exactly one {'' if cap else 'runnable '}block (found {len(cands)})")
        if cap and not re.search(r"\]\([./]*releases/r\d/?\)", sec_text("the code")):
            hard.append("v3 capstone: '## The code' must link its release folder, e.g. [the R1 folder](../../releases/r1/)")
        for b in cands[:1]:
            body = b[2].splitlines()
            n = len(body)
            if n > 60:     # owner, 2026-11-30: "aim ~40 and warn >60, don't fail"
                warn.append(f"L{b[1]}: v3: the end block is {n} lines (aim for about 40; say why in your report)")
            wide = [k for k, l in enumerate(body, 1) if len(l) > 88]
            if wide:
                warn.append(f"L{b[1]}: v3: {len(wide)} end-block line(s) over ~80 characters (they scroll on a phone)")
            if cap and frag(b):
                continue                            # the release folder's tests run it
            if py(b):
                second = next((l.strip() for l in body[1:] if l.strip()), "")
                if not RUN_LINE_RE.match(second):
                    hard.append(f"L{b[1]}: v3: the end block's second line must be "
                                "`# run: <runs | needs key | needs service (X) | needs GPU> · <install>`")
                if not any(o[0] == "text" and o[1] > b[1] and in_sec("the code", o[1]) for o in bl):
                    hard.append(f"L{b[1]}: v3: no ```text output after the end block (until outputs are recorded, "
                                "write `Output pending: filled from a recorded run.`)")
                # a model call, not any variable named client (an MCP or test client) or a comment mentioning one
                code_only = "\n".join(l.split("#", 1)[0] for l in b[2].splitlines())
                calls_model = re.search(r"\b(?:OpenAI|AsyncOpenAI|Anthropic)\(|\.(?:responses|chat\.completions|"
                                        r"embeddings|audio\.\w+|realtime|moderations|messages)\.\w+\(", code_only)
                if calls_model and not re.search(r"^Cost: ", sec_text("the code"), re.M):
                    warn.append("v3: the end block calls a model but has no 'Cost: …' line under its output")
    for b in bl:
        if py(b) and not frag(b) and not in_sec("the code", b[1]):
            if dtype == "career" and day in AI3_CAREER_CODE_OK and in_sec("one example", b[1]):
                continue
            hard.append(f"L{b[1]}: v3: runnable Python outside '## The code': mark it `# fragment`, or fold it into the end block")
    if dtype == "career" and day not in AI3_CAREER_CODE_OK and any(py(b) for b in bl):
        hard.append("v3: a career day has no code")
    if dtype == "career" and day in AI3_CAREER_CODE_OK:   # D98's kata lives in "One example": check it like an end block
        katas = [b for b in bl if py(b) and not frag(b) and in_sec("one example", b[1])]
        if len(katas) != 1:
            hard.append(f"v3: '## One example' needs exactly one kata block (found {len(katas)})")
        for b in katas[:1]:
            body = b[2].splitlines()
            if len(body) > 60:
                warn.append(f"L{b[1]}: v3: the kata is {len(body)} lines (aim for about 40)")
            if any(len(l) > 88 for l in body):
                warn.append(f"L{b[1]}: v3: kata line(s) over ~80 characters (they scroll on a phone)")
            second = next((l.strip() for l in body[1:] if l.strip()), "")
            if not RUN_LINE_RE.match(second):
                hard.append(f"L{b[1]}: v3: the kata's second line must be "
                            "`# run: <runs | needs key | needs service (X) | needs GPU> · <install>`")
            if not any(o[0] == "text" and o[1] > b[1] and in_sec("one example", o[1]) for o in bl):
                hard.append(f"L{b[1]}: v3: no ```text output after the kata (`Output pending: filled from a recorded run.`)")
    frags = [b for b in bl if py(b) and frag(b)]
    if len(frags) > 2:
        warn.append(f"v3: {len(frags)} `# fragment` blocks (earlier blocks only when a step needs an API call's shape)")
    for b in bl:
        if b[0] in ("text", "json") and not in_sec("the code", b[1]) and len(b[2].splitlines()) > 10:
            warn.append(f"L{b[1]}: v3: a {b[0]} shape of {len(b[2].splitlines())} lines (keep shapes to 10 or fewer)")
    # ---- quick check: a quiz of 2–3 questions
    for m in re.finditer(r"^```toy[ \t]+quiz[^\n]*\n(.*?)^```\s*$", text, re.M | re.S):
        try:
            qs = json.loads(m.group(1)).get("questions", [])
        except (json.JSONDecodeError, AttributeError):
            continue                                # check_toys reports bad JSON
        if not 2 <= len(qs) <= 3:
            hard.append(f"v3: the quiz has {len(qs)} question{'' if len(qs) == 1 else 's'} (2–3)")
    # ---- Go deeper: one <details>, after the quiz and before Next, at most ~300 words
    det = [(i, l) for i, l in enumerate(lines, 1) if "<details" in l and not any(b[1] < i <= b[1] + len(b[2].splitlines()) for b in bl)]
    if len(det) > 1:
        hard.append(f"v3: {len(det)} <details> blocks (one 'Go deeper' block at most)")
    for i, l in det[:1]:
        if not re.search(r"<summary>\s*Go deeper:", l + (lines[i] if i < len(lines) else "")):
            hard.append(f"L{i}: v3: the collapsed block's summary must start 'Go deeper:'")
        if not (span.get("quick check", (10**9,))[0] < i < span.get("next", (0,))[0]):
            hard.append(f"L{i}: v3: the Go deeper block goes after '## Quick check' and before '## Next'")
        close = next((j for j in range(i, len(lines) + 1) if "</details>" in lines[j - 1]), len(lines))
        w = _words(re.sub(r"<[^>]+>", " ", "\n".join(lines[i - 1:close])))
        if w > 400:
            hard.append(f"v3: Go deeper is {w} words (at most 300)")
        elif w > 320:
            warn.append(f"v3: Go deeper is {w} words (at most 300)")
    # ---- one Watch out; no "Where we stop"; no meta; no LaTeX
    wo = len(re.findall(r"^> \*\*Watch out:\*\*", text, re.M))
    if wo > 1:
        hard.append(f"v3: {wo} 'Watch out' lines (at most one)")
    if re.search(r"^> \*\*Where we stop", text, re.M):
        hard.append("v3: no 'Where we stop' box in an AI lesson")
    for m in list(META_RE.finditer(prose))[:3]:
        hard.append(f"v3: meta phrase {m.group(0)!r}: say the thing instead (LESSON_STANDARD §2.0 'Say it once')")
    fill = FILLER_RE.findall(prose)
    if fill:
        warn.append(f"v3: filler words: {', '.join(sorted({f.lower() for f in fill}))} (STYLE_GUIDE §1)")
    if "$$" in prose:
        hard.append("v3: no LaTeX in AI lessons (KaTeX is off): write formulas as plain text or a table")
    # ---- Next: one sentence
    if len(re.findall(r"[.!?](?:\s|$)", re.sub(r"\]\([^)]*\)", "]", sec_text("next")))) > 2:
        warn.append("v3: '## Next' runs past one or two sentences")
    # ---- pictures and size
    for b in mermaids:
        body = re.sub(r"\A\s*---\n.*?\n---\n", "", b[2], flags=re.S)   # YAML config front matter isn't the diagram
        n = len([l for l in body.splitlines() if l.strip() and not l.strip().startswith("%%")])
        if n > 18:
            warn.append(f"L{b[1]}: v3: a {n}-line diagram (one point, about 8 nodes)")
    if dtype in ("concept", "decision") and len(mermaids) < 2:
        warn.append(f"v3: {len(mermaids)} diagram(s); a concept lesson usually has 3–5")
    rows, tables, fenced = 0, [], False
    for ln in lines + [""]:
        if ln.startswith("```"):
            fenced = not fenced
        if not fenced and ln.startswith("|"):     # tables in the page, not inside code blocks
            rows += 1
        elif rows:
            tables.append(rows - 2)
            rows = 0
    if any(r > 6 for r in tables):
        warn.append(f"v3: a table with {max(tables)} rows (steps use 5 or fewer)")
    core = re.sub(r"<details>.*?</details>", " ", prose, flags=re.S)
    prose_words = _words("\n".join(l for l in core.splitlines() if not l.startswith(("|", "#", "<"))))
    # Length is prose only (owner, 2026-11-30): "keep it 400–800; don't go beyond 1,200 unless really necessary;
    # fail past 2,000". Code, the quiz, playground settings and diagrams don't count.
    if prose_words > 2000:
        hard.append(f"v3 length: {prose_words} words of prose (400–800; past 2,000 fails)")
    elif prose_words > 1200:
        warn.append(f"v3 length: {prose_words} words of prose, past 1,200: only if the idea really needs it (target 400–800)")
    elif not 400 <= prose_words <= 800:
        warn.append(f"v3 length: {prose_words} words of prose (target 400–800)")
    warn.append(f"v3 stats: {dtype} day · {prose_words} words of prose · {len(mermaids)} diagrams")
    return hard, warn


STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}


# --------------------------------------------------------------------------- parsing
def blocks(text: str):
    """Yield (lang, start_line, code) for fenced blocks. Returns also fence parity."""
    out, in_block, lang, buf, start = [], False, "", [], 0
    for i, line in enumerate(text.splitlines(), 1):
        m = FENCE_RE.match(line)
        if not in_block and m:
            in_block, lang, buf, start = True, m.group(1).lower(), [], i
            continue
        if in_block and line.strip() == "```":
            out.append((lang, start, "\n".join(buf)))
            in_block = False
            continue
        if in_block:
            buf.append(line)
    return out, not in_block


def parses(src: str) -> str | None:
    err = None
    for cand in (src, textwrap.dedent(src)):
        try:
            ast.parse(cand)
            return None
        except SyntaxError as e:  # keep first error
            err = err or f"line {e.lineno}: {e.msg}"
    return err


def defined_names(tree: ast.AST) -> set[str]:
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def check_imports(sid: str, src: str, sibling_modules: set[str]) -> list[str]:
    """Flag `from X import Y` where Y is defined in this same stitched script."""
    try:
        tree = ast.parse(textwrap.dedent(src))
    except SyntaxError:
        return []
    defined = defined_names(tree)
    errs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            top = node.module.split(".")[0]
            if top in STDLIB:
                continue
            clash = [a.name for a in node.names if a.name in defined]
            if clash:
                errs.append(
                    f"script_id '{sid}' imports {clash} from '{node.module}' but defines them in the same "
                    f"stitched script — split into separate script_ids (…/{top}) or drop the import"
                )
            elif top not in sibling_modules and _looks_local(top):
                errs.append(
                    f"script_id '{sid}' imports from '{node.module}', which is neither installed-looking nor a "
                    f"sibling script_id in this lesson (multi-file project? name a script_id …/{top})"
                )
    return errs


KNOWN_THIRD_PARTY = {
    "openai", "anthropic", "torchvision", "mlflow", "joblib", "tiktoken", "pydantic", "pydantic_ai", "numpy", "pandas", "sklearn", "scipy",
    "sqlglot", "rank_bm25", "bs4", "yaml", "pypdf", "pdfplumber", "sentence_transformers",
    "matplotlib", "plotly", "langchain", "langchain_core", "langchain_openai", "langchain_community",
    "langchain_chroma", "langchain_text_splitters", "langgraph", "llama_index", "dspy", "crewai", "crewai_tools",
    "chromadb", "psycopg", "psycopg2", "pgvector", "sqlalchemy", "ragas", "datasets", "langsmith", "phoenix",
    "openinference", "opentelemetry", "guardrails", "nemoguardrails", "presidio_analyzer", "presidio_anonymizer",
    "spacy", "docker", "ollama", "llama_cpp", "vllm", "unsloth", "trl", "peft", "transformers", "torch",
    "bitsandbytes", "accelerate", "fastapi", "uvicorn", "starlette", "httpx", "requests", "aiohttp", "celery",
    "redis", "streamlit", "gradio", "mcp", "fastmcp", "cohere", "voyageai", "sentence_transformers", "neo4j",
    "tenacity", "pytest", "syrupy", "dotenv", "bs4", "pypdf", "pdfplumber", "fitz", "pymupdf", "docling",
    "unstructured", "jwt", "websockets", "boto3", "hvac", "wandb", "rank_bm25", "jinja2", "yaml", "rich",
    "typer", "click", "tqdm", "deepeval", "promptfoo", "litellm", "instructor", "google", "mangum", "psutil",
    "agents", "a2a", "jsonschema", "pydantic_settings", "sse_starlette", "duckdb", "lancedb", "qdrant_client",
    "pinecone", "weaviate", "elasticsearch", "markdown", "PIL", "cv2", "pytesseract", "whisper", "soundfile",
    "evaluate", "rouge_score", "nltk", "networkx", "faiss", "annoy", "hnswlib", "llm_guard", "lakera",
    "opik", "langfuse", "arize", "mlflow", "prometheus_client", "structlog", "loguru", "orjson", "ujson",
    "awq", "gptcache", "langchain_ollama", "langchain_anthropic", "langchain_cohere", "mem0", "e2b",
    "e2b_code_interpreter", "modal", "tavily", "duckduckgo_search", "braintrust", "markitdown", "llama_parse",
    "huggingface_hub", "safetensors", "gguf", "openai_agents", "nest_asyncio", "anyio", "trio", "numba",
    "rq", "fakeredis", "redisvl", "fpdf",
    "markdown_it", "nh3", "lupa",
}


def _looks_local(top: str) -> bool:
    if top in KNOWN_THIRD_PARTY:
        return False
    try:
        import importlib.util
        return importlib.util.find_spec(top) is None
    except (ImportError, ValueError):
        return True


# --------------------------------------------------------------------------- checks
def check_file(path: Path, opts: dict) -> tuple[list[str], list[str], dict]:
    hard, warn = [], []
    prof = profile_for(path)
    text = path.read_text(encoding="utf-8")
    if prof is PROFILES["ai"] and DAY_DIR_RE.search(str(path)) and not AT_A_GLANCE.search(text):
        prof = PROFILES["ai3"]      # a rewritten (v3) AI lesson: LESSON_STANDARD §2.2
    bl, balanced = blocks(text)
    if not balanced or sum(1 for ln in text.splitlines() if ln.startswith("```")) % 2:
        hard.append("unbalanced code fences")

    m = DAY_DIR_RE.search(str(path))
    day = m.group(1) if m else None

    # ---- python
    groups: dict[str, list[tuple[int, str]]] = {}
    fragments = set()
    for lang, start, code in bl:
        if lang not in ("python", "py"):
            continue
        first = code.lstrip().splitlines()[0] if code.strip() else ""
        sm = SCRIPT_ID_RE.match(first.strip())
        is_frag = "# fragment" in code
        if not sm:
            if not is_frag:
                hard.append(f"L{start}: python block has no first-line `# script_id:` (or `# fragment`)")
            continue
        sid = sm.group(1)
        if day and not sid.startswith(f"day_{day}_"):
            hard.append(f"L{start}: script_id '{sid}' does not start with day_{day}_")
        leaf = sid.rsplit("/", 1)[-1]
        if prof is PROFILES["ml"] and leaf in sys.stdlib_module_names:
            hard.append(f"L{start}: script_id '{sid}' ends in '{leaf}', a standard-library module name: the "
                        f"extracted {leaf}.py would shadow it (pick another name)")
        groups.setdefault(sid, []).append((start, code))
        if is_frag:
            fragments.add(sid)
    # Multi-file projects: script_id = day_NNN_<slug>/<relative/module/path> (e.g. …/api/routers/health).
    # Both the top package ("api") and the leaf module ("health") count as importable siblings.
    sibling_modules = set()
    for sid in groups:
        rel = sid.split("/", 1)[1] if "/" in sid else sid
        segs = rel.split("/")
        sibling_modules |= {segs[0], segs[-1]}
    for sid, parts in groups.items():
        if sid in fragments:
            continue
        src = "\n".join(c for _, c in parts)
        err = parses(src)
        if err:
            hard.append(f"script_id '{sid}' (from L{parts[0][0]}) does not parse when stitched: {err}")
            continue
        hard.extend(check_imports(sid, src, sibling_modules))

    # ---- deprecated patterns in code
    for lang, start, code in bl:
        if lang in ("mermaid", "text", "markdown", "md"):
            continue
        for rx, why in prof["deprecated"]:
            for mm in rx.finditer(code):
                line = code.splitlines()[code[: mm.start()].count("\n")]
                if re.search(r"(deprecated|don't|do not|never|legacy|old:|❌)", line, re.I):
                    continue  # explicitly labelled as the anti-pattern
                hard.append(f"L{start}: deprecated pattern in code: {why}")

    # ---- mermaid
    mermaids = [(s, c) for lang, s, c in bl if lang == "mermaid"]
    if opts["mermaid"] and mermaids:
        mmdc = shutil.which("mmdc")
        if not mmdc:
            warn.append("--mermaid requested but `mmdc` not found")
        else:
            with tempfile.TemporaryDirectory() as td:
                for s, code in mermaids:
                    src, out = Path(td, f"d{s}.mmd"), Path(td, f"d{s}.svg")
                    src.write_text(code, encoding="utf-8")
                    extra = ["-p", os.environ["MMDC_PUPPETEER_CONFIG"]] if os.environ.get("MMDC_PUPPETEER_CONFIG") else []
                    r = subprocess.run([mmdc, "-q", "-i", str(src), "-o", str(out), *extra],
                                       capture_output=True, text=True, timeout=120)
                    if r.returncode != 0 or not out.exists():
                        msg = (r.stderr or r.stdout).strip().splitlines()
                        msg = " | ".join(x.strip() for x in msg[:3])
                        hard.append(f"L{s}: mermaid does not render: {msg[:240]}")

    # ---- links (skip links inside code blocks)
    prose = _strip_code(text)
    for mm in LINK_RE.finditer(prose):
        target = mm.group(2)
        if target.startswith(("http://", "https://")):
            if opts["online"]:
                bad = _url_bad(target)
                if bad:
                    hard.append(f"external link fails ({bad}): {target}")
            continue
        if target.startswith(("#", "mailto:")):
            continue
        rel = target.split("#", 1)[0]
        if not rel:
            continue
        if not (path.parent / rel).resolve().exists():
            (hard if opts["links_final"] else warn).append(f"relative link does not resolve (yet): {target}")

    # ---- template (lessons only; primers have their own anatomy)
    if prof is PROFILES["ai3"] and day:
        hard.extend(check_toys(text))
        if opts["template"]:
            h3, w3 = check_ai3(path, text, bl, int(day), opts.get("budget"))
            hard.extend(h3)
            warn.extend(w3)
    elif opts["template"] and day:
        if prof is PROFILES["ml"]:
            # STYLE_GUIDE §2.4: the callout's chart or diagram goes right after the blockquote, not inside it
            cm = re.search(r"^> \*\*The idea in one picture.*?(?=^(?!>))", text, re.M | re.S)
            if cm and re.search(r"^>\s*(!\[|```)", cm.group(0), re.M):
                hard.append("template: the 'idea in one picture' chart/diagram must sit after the blockquote, not inside it")
        required = list(prof["template"])
        if prof["concept"] and not re.search(r"setup|project", path.parent.name):
            required += ML_CONCEPT
        if prof is PROFILES["ml"]:
            hard.extend(check_toys(text))
            hard.extend(check_prices(text))
        for name, rx in required:
            if not rx.search(prose):
                hard.append(f"template: missing section '{name}'")
        ex = re.search(r"^#{2,3} .*exercises.*$(.*?)(?=^#{2} |\Z)", prose, re.I | re.M | re.S)
        if ex and "<details" not in text[text.find(ex.group(0)[:40]):]:
            warn.append("exercises have no collapsible <details> solutions")

    if opts.get("budget") is not None and day and prof is not PROFILES["ai3"]:   # v3 length: check_ai3
        st = budget_stats(text, math=prof is PROFILES["ml"])
        be, bw = check_budget(st, capstone=opts.get("capstone", False) or "capstone" in path.parent.name, prof=prof)
        (hard if opts["budget"] else warn).extend(be)
        warn.extend(bw)
        if prof["core"] is None:   # ML (v2): no budget sections, so report only what still means something
            warn.append(f"stats: {st['core_words']} words, {st['body_scripts']} scripts")
        else:
            warn.append(f"budget stats: core={st['core_words']}w deeper={st['deeper_words']}w body_scripts={st['body_scripts']} deeper_scripts={st['deeper_scripts']} solutions={st['solutions']} longest_solution={st['longest_solution']}L")
    stats = {
        "words": len(re.findall(r"\b\w+\b", prose)),
        "py_scripts": len(groups),
        "mermaid": len(mermaids),
        "links": len(LINK_RE.findall(prose)),
    }
    return hard, warn, stats


def budget_stats(text: str, math: bool = False) -> dict:
    """Split prose into core / go-deeper / exercise-solution buckets and count scripts.
    math=True (the ML course): a $$…$$ display block counts as no words and an inline $…$ formula as one,
    so writing an equation never costs budget; and the References section isn't counted, so crediting a
    dataset never costs teaching words."""
    core = deeper = sol_words = interview_words = 0
    in_code = False; depth = 0; section = ""; ex_details = 0; in_math = False
    body_ids, deeper_ids, sol_lines, cur_sid, cur_in_ex = set(), set(), {}, None, False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
            cur_sid = None
            continue
        if in_code:
            m = SCRIPT_ID_RE.match(line.strip())
            if m:
                cur_sid = m.group(1); cur_in_ex = section.lower().startswith("exercises")
                if cur_in_ex or cur_sid.rsplit("/", 1)[-1].startswith("solution"):
                    sol_lines.setdefault(cur_sid, 0)
                elif depth > 0:
                    deeper_ids.add(cur_sid)   # inside an optional Go Deeper <details>
                else:
                    body_ids.add(cur_sid)
            if cur_sid in sol_lines:
                sol_lines[cur_sid] += 1
            continue
        if math and line.strip().startswith("$$"):
            # a one-line $$…$$ stays outside; otherwise this line opens or closes a display block
            if not (line.strip() != "$$" and line.strip().endswith("$$") and len(line.strip()) > 4):
                in_math = not in_math
            continue
        if math and in_math:
            continue
        if math:
            line = re.sub(r"\$[^$\n]+\$", "x", line)
        if line.startswith("## "):
            section = line[3:].strip()
        if math and section.lower().startswith("references"):
            continue
        opens, closes = line.count("<details"), line.count("</details>")
        if opens and section.lower().startswith("exercises"):
            ex_details += opens
        words = len(re.findall(r"\b\w+\b", re.sub(r"<[^>]+>|`[^`]*`|\]\([^)]*\)", " ", line)))
        if depth > 0 or opens:
            if section.lower().startswith("exercises"):
                sol_words += words
            elif section.lower().startswith("interview check"):
                interview_words += words   # collapsible interview answers (ML course): neither core nor Go Deeper
            else:
                deeper += words
        else:
            core += words
        depth = max(0, depth + opens - closes)
    return {"core_words": core, "deeper_words": deeper, "solution_words": sol_words, "interview_words": interview_words,
            "body_scripts": len(body_ids - deeper_ids), "deeper_scripts": len(deeper_ids), "solutions": ex_details,
            "longest_solution": max(sol_lines.values()) if sol_lines else 0}


def check_budget(st: dict, capstone: bool = False, prof: dict | None = None) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    prof = prof or PROFILES["ai"]
    smax, swarn = (15, 12) if capstone else (10, 8)
    def rule(cond_err, cond_warn, msg):
        (errs if cond_err else warns if cond_warn else []).append(msg)
    if prof["core"] is None:   # no word or exercise budget (the ML course): only the script count is capped
        rule(st["body_scripts"] > smax, False, f"budget: {st['body_scripts']} scripts (max {smax})")
        return errs, warns
    lo, hi, cap = prof["core"]
    sol_warn, sol_max = prof["solutions"]
    rule(st["core_words"] > cap, st["core_words"] > hi or st["core_words"] < min(lo, 1800),
         f"budget: core prose {st['core_words']} words (target {lo:,}-{hi:,}; move depth into a 'Go Deeper' <details>)")
    rule(st["deeper_words"] > 1500, st["deeper_words"] > 1200, f"budget: Go Deeper prose {st['deeper_words']} words (max 1,500)")
    rule(st["body_scripts"] > smax, st["body_scripts"] > swarn, f"budget: {st['body_scripts']} body scripts (target {'~12 for a capstone' if capstone else '7-8'}; max {smax})")
    rule(st["deeper_scripts"] > 3, False, f"budget: {st['deeper_scripts']} Go Deeper scripts (max 3)")
    rule(st["solutions"] > sol_max, st["solutions"] > sol_warn,
         f"budget: {st['solutions']} exercise solutions (target {'3 + 1 optional stretch' if sol_warn == 4 else '2 + 1 stretch'})")
    rule(st["longest_solution"] > 60, st["longest_solution"] > 40, f"budget: longest solution script {st['longest_solution']} lines (keep <= 40)")
    return errs, warns


def _strip_code(text: str) -> str:
    out, in_block = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            in_block = not in_block
            continue
        if not in_block:
            out.append(re.sub(r"`[^`]*`", "", line))
    return "\n".join(out)


_URL_CACHE: dict[str, str | None] = {}


def _url_bad(url: str) -> str | None:
    if url in _URL_CACHE:
        return _URL_CACHE[url]
    res = None
    headers = {"User-Agent": "Mozilla/5.0 (lesson-link-check)"}
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as r:
                res = None if r.status < 400 else f"HTTP {r.status}"
            break
        except urllib.error.HTTPError as e:
            res = f"HTTP {e.code}"
            if method == "HEAD" and e.code in (403, 405, 429, 501):
                continue  # some hosts reject HEAD / bots; retry with GET
            break
        except urllib.error.URLError as e:
            # Corporate TLS interception ("self-signed certificate in certificate chain") is an
            # environment problem, not a dead link: retry existence-only without verification.
            if "CERTIFICATE_VERIFY_FAILED" in str(e) or "certificate" in str(e).lower():
                try:
                    import ssl
                    req = urllib.request.Request(url, method="GET", headers=headers)
                    with urllib.request.urlopen(req, timeout=15, context=ssl._create_unverified_context()) as r:
                        res = None if r.status < 400 else f"HTTP {r.status}"
                    break
                except urllib.error.HTTPError as e2:
                    res = f"HTTP {e2.code}"
                    break
                except Exception as e2:
                    res = type(e2).__name__
            else:
                res = type(e).__name__
        except Exception as e:  # DNS, timeout
            res = type(e).__name__
    if res and res.startswith("HTTP 429"):
        res = None  # rate-limited is not "broken"
    _URL_CACHE[url] = res
    return res


def extract_scripts(path: Path, out_dir: Path) -> list[Path]:
    """Write each script_id group (stitched in document order) to out_dir/<script_id>.py."""
    text = path.read_text(encoding="utf-8")
    bl, _ = blocks(text)
    groups: dict[str, list[str]] = {}
    for lang, _start, code in bl:
        if lang not in ("python", "py"):
            continue
        first = code.lstrip().splitlines()[0] if code.strip() else ""
        sm = SCRIPT_ID_RE.match(first.strip())
        if sm and "# fragment" not in code:
            groups.setdefault(sm.group(1), []).append(code)
    written = []
    for sid, parts in groups.items():
        f = out_dir / f"{sid}.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
        written.append(f)
    return written


def main(argv: list[str]) -> int:
    flags = {a for a in argv[1:] if a.startswith("--")}
    extract_to = next((a.split("=", 1)[1] for a in flags if a.startswith("--extract=")), None)
    paths = [Path(a) for a in argv[1:] if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    opts = {
        "mermaid": "--mermaid" in flags,
        "online": "--online" in flags,
        "links_final": "--links-final" in flags,
        "template": "--no-template" not in flags,
        "budget": True if "--budget" in flags else False,
        "capstone": "--capstone" in flags,
    }
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            found = sorted(p.rglob("Day_*/*.md")) + sorted(p.rglob("Appendix_Primers/*.md"))
            # never check the archived v1 course or scratch artifacts
            files += [f for f in found if not ({"archive", ".restructure"} & set(f.relative_to(p).parts))]
        else:
            files += [p]
    if extract_to:
        for f in files:
            for w in extract_scripts(f, Path(extract_to)):
                print(f"extracted: {w}")
    total_hard = 0
    for f in files:
        hard, warn, st = check_file(f, opts)
        total_hard += len(hard)
        if hard or warn or "--quiet" not in flags:
            print(f"{f}  [{st['words']}w, {st['py_scripts']} scripts, {st['mermaid']} diagrams, {st['links']} links]")
            for e in hard:
                print(f"  ERROR: {e}")
            pending = [w for w in warn if w.startswith("relative link does not resolve (yet)")]
            for w in warn:
                if w not in pending:
                    print(f"  warn:  {w}")
            if pending:   # links to days not written yet: one line, so the budget line stays visible
                print(f"  warn:  {len(pending)} relative link(s) don't resolve yet (days not written?); "
                      f"run course_qa to tell those from wrong paths")
    print(f"\n{len(files)} file(s); {total_hard} error(s).")
    return 1 if total_hard else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
