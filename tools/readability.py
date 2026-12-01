#!/usr/bin/env python3
"""
Readability of a lesson's core prose: average sentence length and Flesch reading ease.

Usage:  python3 tools/readability.py <lesson.md | dir> [--strict]

Core prose = the lesson minus code blocks, <details> blocks (Go Deeper, solutions, interview answers),
math, tables, images and link targets. The targets (LESSON_STANDARD §3, every course):
18 or fewer words per sentence on average, at most 3 sentences over 30 words, Flesch reading ease >= 60.
Prints the numbers and the longest sentences; --strict exits 1 when a target is missed.
Stdlib only; the syllable count is a heuristic, so treat the score as a guide (±5), not a grade. In the AI course,
the technical words in TECH_STEMS count as at most 2 syllables.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

TARGET_AVG, MAX_SENT, MAX_LONG, MIN_FLESCH = 18.0, 30, 3, 60.0


def core_prose(md: str) -> str:
    s = re.sub(r"```.*?```", "", md, flags=re.S)
    s = re.sub(r"<details>.*?</details>", "", s, flags=re.S)
    s = re.sub(r"\$\$.*?\$\$", "", s, flags=re.S)
    s = re.sub(r"\$[^$\n]+\$", "x", s)                 # inline math reads as one word
    s = re.sub(r"`[^`]*`", "x", s)                      # inline code reads as one word
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)          # images
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)      # links keep their text
    items: list[str] = []      # paragraphs and bullet items, with their wrapped lines rejoined
    cur: list[str] = []

    def flush() -> None:
        if cur:
            t = re.sub(r"\*\*|__|\*|~~", "", " ".join(cur)).strip()   # bold, italics, strikethrough
            if t:
                items.append(t if re.search(r"[.!?:]$", t) else t + ".")  # a bullet counts as a sentence
            cur.clear()

    for ln in s.splitlines():
        t = ln.strip()
        if not t or t.startswith(("|", "#", "<", "---")):
            flush()                                     # blank lines, tables, headings, HTML, rules
            continue
        t = re.sub(r"^(>\s*)+", "", t)                 # quote marks
        if re.match(r"^([-*]|\d+\.)\s+", t):           # a new bullet or numbered item
            flush()
            t = re.sub(r"^([-*]|\d+\.)\s+", "", t)
        if t:
            cur.append(t)
    flush()
    return "\n".join(items)


# The AI course (courses/ai) can't avoid some long technical words. Each counts as at most 2 syllables, so a defined
# term like "embedding" doesn't drag Flesch down: an allowlist, not looser targets (ai-v3 plan, step 4). Stems match
# the start of a word.
TECH_STEMS = ("token", "embed", "retriev", "rerank", "latenc", "inferen", "citation", "validat", "evaluat",
              "orchestrat", "observab", "determinis", "probabilit", "concurren", "idempoten", "authoriz",
              "authenticat", "configur", "hallucinat", "semantic", "multimodal", "vector", "parameter", "schema",
              "quantiz", "tenant", "moderation", "injection", "telemetry", "transformer", "checkpoint", "metadata",
              "dataset", "serializ", "asynchronous", "synchronous", "interpreter", "guardrail", "pydantic",
              "anthropic", "openai", "langgraph")


def syllables(word: str, tech: bool = False) -> int:
    w = word.lower()
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    if tech and w.startswith(TECH_STEMS):
        n = min(n, 2)
    return max(1, n)


# Periods that don't end a sentence: common abbreviations, single-letter initials ("J."), decimals.
# "No." counts only as "number" ("No. 5"), so a sentence ending "…yes or no." still ends there.
ABBREV = re.compile(r"\b(?:a\.m|p\.m|e\.g|i\.e|vs|etc|approx|Dr|Mr|Ms|Mrs|Fig|Eq|cf)\.|\b(?-i:No)\.(?=\s*\d)", re.I)
INITIAL = re.compile(r"(?<=, )[A-Z]\.|(?<=[\s(])[A-Z]\.(?=\s+(?:[A-Z]\.|and\b|[A-Z][a-z]+,))")   # "Gama, J." / "H. and"


def measure(text: str, tech: bool = False) -> dict:
    for rx in (ABBREV, INITIAL):
        text = rx.sub(lambda m: m.group(0).replace(".", ""), text)
    # A sentence also ends after closing quotes or brackets: 'Ask "is it ORB-1101?" Then…' is two sentences.
    sents = [s for s in re.split(r"(?<=[.!?])\s+|(?<=[.!?][\"”’')\]])\s+|\n", text)
             if len(re.findall(r"[A-Za-z]+", s)) >= 3]
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", text)
    if not sents or not words:
        return {"words": 0, "sentences": 0, "avg": 0.0, "flesch": 0.0, "long": []}
    avg = len(words) / len(sents)
    flesch = 206.835 - 1.015 * avg - 84.6 * (sum(syllables(w, tech) for w in words) / len(words))
    long = sorted(((len(re.findall(r"[A-Za-z]+", s)), s) for s in sents), reverse=True)
    return {"words": len(words), "sentences": len(sents), "avg": avg, "flesch": flesch,
            "long": [(n, s) for n, s in long if n > MAX_SENT]}


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    files = []
    for a in args:
        p = Path(a)
        files += sorted(p.rglob("Day_*/*.md")) if p.is_dir() else [p]
    missed = 0
    for f in files:
        tech = "courses/ai/" in f.resolve().as_posix()      # the AI course's allowlist (TECH_STEMS)
        m = measure(core_prose(f.read_text(encoding="utf-8")), tech)
        ok = m["avg"] <= TARGET_AVG and len(m["long"]) <= MAX_LONG and m["flesch"] >= MIN_FLESCH
        missed += not ok
        print(f"{f}: {m['words']} words, {m['sentences']} sentences, {m['avg']:.1f} words/sentence, "
              f"{len(m['long'])} over {MAX_SENT} words, Flesch {m['flesch']:.0f}  {'OK' if ok else 'MISSES TARGET'}")
        for n, s in m["long"][:5]:
            print(f"  long ({n} words): {s[:160]}{'…' if len(s) > 160 else ''}")
    return 1 if missed and "--strict" in argv else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
