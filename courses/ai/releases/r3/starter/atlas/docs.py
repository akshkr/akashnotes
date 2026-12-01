# atlas/docs.py: the Orbit docs and the keyword search over them. Both search paths use it:
# atlas/mcp_server.py (Day 40) serves keyword_search(), and atlas/tools.py falls back to it in-process.
# Stdlib only, so the MCP server starts fast. Env: ORBIT_DATA.
import re
from functools import cache

from atlas.config import DATA_DIR

DOC_IDS = frozenset(p.stem for p in (DATA_DIR / "docs").glob("*.md"))


@cache
def _docs() -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted((DATA_DIR / "docs").glob("*.md"))}


def doc_text(doc_id: str) -> str:
    return _docs()[doc_id]


def doc_meta(doc_id: str) -> dict:  # front matter lines look like "applies_to: 2.x"
    head = doc_text(doc_id).split("---")[1]
    return dict(ln.split(": ", 1) for ln in head.strip().splitlines() if ": " in ln)


def keywords(query: str) -> list[str]:
    return re.findall(r"[a-z0-9-]{3,}", query.lower())


def keyword_search(query: str, k: int) -> list[dict]:  # keyword stand-in for Index.search (Day 52)
    words = keywords(query)
    scored = sorted(((sum(t.lower().count(w) for w in words), d) for d, t in _docs().items()), reverse=True)
    return [{"doc_id": d, "title": doc_meta(d).get("title"), "applies_to": doc_meta(d).get("applies_to")}
            for s, d in scored[:k] if s]
