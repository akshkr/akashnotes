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
# The playgrounds the site renders (ai-blog components/lesson/toys.ts); STYLE_GUIDE §5 documents their settings.
# The full list and each one's settings: docs/PLAYGROUNDS.md (the contract between writers and the blog).
ML_TOYS = {"line-fit", "sigmoid", "backprop", "quiz",
           "rule-filter", "correlation", "holdout", "weighted-sum", "gradient-descent", "poly-fit", "prep",
           "classify-2d", "margin", "kmeans", "pca", "tfidf", "bayes", "split", "ensemble", "permutation", "search",
           "minibatch", "softmax", "depth", "convolution", "layers", "embedding", "gridworld", "latency", "drift",
           "fairness", "capacity"}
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

PROFILES = {
    "ai": {"template": TEMPLATE, "deprecated": DEPRECATED, "core": (2000, 3000, 3300), "solutions": (4, 5), "concept": False},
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
    """ML playground fences: a known name, valid JSON settings, one in "Try it" and a quiz in "Quick check"."""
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
        if name not in ML_TOYS:
            errs.append(f"playground: unknown toy '{name}' (known: {', '.join(sorted(ML_TOYS))})")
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
    if opts["template"] and day:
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

    if opts.get("budget") is not None and day:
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
