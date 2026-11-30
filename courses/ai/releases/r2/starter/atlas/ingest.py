# atlas/ingest.py: Day 24's Document + Day 25's chunk() (compact, Markdown-aware) + Day 27's ACL,
# plus NEW issue_to_document(issue, record). Install: uv add tiktoken pydantic · Offline, $0.
# Env: ORBIT_DATA, ATLAS_R1_RECORDS (default out/issue_records.jsonl from R1)
import os
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import tiktoken

from atlas.config import DATA_DIR
from atlas.schemas import DocChunk, Issue, IssueRecord, load_issues, load_jsonl

R1_RECORDS = Path(os.environ.get("ATLAS_R1_RECORDS", "out/issue_records.jsonl"))


@dataclass
class Document:                         # Day 24's contract
    id: str
    title: str
    text: str
    source: str                         # "docs" | "issue": decides who may read it
    metadata: dict = field(default_factory=dict)


def load_docs(root: Path = DATA_DIR) -> list[Document]:
    """Day 24, compact: Markdown pages with flat `key: value` front matter (inline # comments dropped)."""
    docs = []
    for path in sorted((root / "docs").glob("*.md")):
        _, head, body = path.read_text(encoding="utf-8").split("---", 2)
        meta = {}
        for line in head.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.split(" #")[0].strip().strip('"')
        docs.append(Document(meta.pop("id"), meta.pop("title"), body.strip(), "docs", meta))
    return docs


@lru_cache(maxsize=1)
def _enc() -> tiktoken.Encoding:
    return tiktoken.get_encoding("o200k_base")          # Day 4: approximate for GPT-6, fine for budgets


def count_tokens(text: str) -> int:
    return len(_enc().encode(text, disallowed_special=()))


HEADING = re.compile(r"(#{1,6}) +(.+)")


def sections(text: str) -> list[tuple[str, str]]:
    """(heading trail, text) per Markdown section. Lines inside ``` fences are never headings."""
    out, trail, buf, fence = [], [], [], False
    for line in text.splitlines(keepends=True):
        if line.startswith("```"):
            fence = not fence
        elif not fence and (m := HEADING.match(line)):
            if "".join(buf).strip():
                out.append((" › ".join(t for _, t in trail), "".join(buf)))
            level = len(m.group(1))
            trail, buf = [(lv, t) for lv, t in trail if lv < level] + [(level, m.group(2).strip())], []
        buf.append(line)
    return out + ([(" › ".join(t for _, t in trail), "".join(buf))] if "".join(buf).strip() else [])


def blocks(text: str) -> list[str]:
    """Paragraphs split at blank lines, except inside a fence: code stays whole."""
    out, cur, fence = [], [], False
    for line in text.splitlines(keepends=True):
        fence = fence != line.startswith("```")
        cur.append(line)
        if not fence and not line.strip():
            out, cur = out + ["".join(cur)], []
    return [b for b in out + ["".join(cur)] if b.strip()]


def chunk(doc: Document, *, max_tokens: int = 400) -> list[DocChunk]:
    """Day 25, compact: one section at a time, packing whole paragraphs up to max_tokens."""
    pieces: list[tuple[str, str]] = []
    for trail, text in sections(doc.text):
        cur = ""
        for block in blocks(text):
            if cur and count_tokens(cur + block) > max_tokens:
                pieces, cur = pieces + [(trail, cur)], ""
            cur += block
        pieces += [(trail, cur)] if cur.strip() else []
    meta = {k: v for k, v in doc.metadata.items() if k != "header"}
    base = doc.metadata.get("header") or f"Orbit docs › {doc.title} (applies to {meta.get('applies_to', 'all')})"
    return [DocChunk(id=f"{doc.id}#{i}", doc_id=doc.id, section=trail or doc.title,
                     applies_to=meta.get("applies_to", "all"), text=text.strip(), position=i,
                     n_tokens=count_tokens(text), header=f"{base} › {trail}" if trail else base,
                     metadata={**meta, "source": doc.source, "allowed_groups": acl_for(doc)})
            for i, (trail, text) in enumerate(pieces)]


def embed_text(c: DocChunk) -> str:
    """Day 25: what the embedder and BM25 see. Show and cite c.text alone."""
    return f"{c.header}\n\n{c.text}" if c.header else c.text


def acl_for(doc: Document) -> list[str]:
    # Day 27: issues quote reporter emails, hosts and pasted tokens, so only maintainers may read them.
    # An unknown source gets no groups: invisible to everyone until someone decides (fail closed).
    return {"docs": ["public"], "issue": ["maintainers"]}.get(doc.source, [])


def _labels(issue: Issue, prefix: str) -> list[str]:
    return [label.split(":", 1)[1] for label in issue.labels if label.startswith(prefix)]


def issue_to_document(issue: Issue, record: IssueRecord | None = None) -> Document:
    """NEW: R1's record becomes filterable metadata, and its summary becomes the chunk header."""
    if record:
        meta = {"type": record.type, "components": list(record.components), "severity": record.severity,
                "error_codes": list(record.error_codes), "version": record.orbit_version}
        summary = record.summary
    else:                                # no R1 record: the tracker's labels, less precise but useful
        meta = {"type": next(iter(_labels(issue, "type:")), None), "components": _labels(issue, "comp:"),
                "severity": next(iter(_labels(issue, "severity:")), None),
                "error_codes": list(issue.error_codes), "version": issue.orbit_version}
        summary = issue.title
    major = (meta["version"] or "").split(".")[0]
    meta |= {"applies_to": f"{major}.x" if major else "all", "state": issue.state, "r1": record is not None,
             "header": f"Orbit issue #{issue.id} ({meta['type']}; {', '.join(meta['components']) or '-'}): {summary}"}
    comments = "\n\n".join(f"{c.author}: {c.body}" for c in issue.comments)
    return Document(f"issue-{issue.id}", issue.title, f"{issue.body}\n\n{comments}".strip(), "issue", meta)


def load_r1_records(path: Path = R1_RECORDS) -> dict[int, IssueRecord]:
    """R1's output (Day 22): one row per issue; `record` is null where extraction failed or was skipped."""
    if not path.exists():
        return {}
    return {row["id"]: IssueRecord.model_validate(row["record"]) for row in load_jsonl(path) if row.get("record")}


def build_corpus(*, include_issues: bool = True, records: dict[int, IssueRecord] | None = None) -> list[DocChunk]:
    records = load_r1_records() if records is None else records
    docs = load_docs() + ([issue_to_document(i, records.get(i.id)) for i in load_issues()] if include_issues else [])
    return [c for d in docs for c in chunk(d)]


FILTER_KEYS = ("applies_to", "doc_id", "source")     # scalar keys: str = equals, list = any of (Day 27)
ARRAY_KEYS = ("error_codes", "components")           # NEW: list-valued keys, "contains any"
Filters = dict[str, str | list[str]]


def check_filters(filters: Filters | None, groups: Sequence[str]) -> Filters:
    """Fail closed (Day 27): no groups means no access; an unknown key is an error, not ignored."""
    if not groups or isinstance(groups, str):
        raise ValueError("groups must be a non-empty sequence such as ('public',)")
    unknown = set(filters or {}) - set(FILTER_KEYS) - set(ARRAY_KEYS)
    if unknown:
        raise ValueError(f"unknown filter keys {sorted(unknown)}; allowed: {FILTER_KEYS + ARRAY_KEYS}")
    return filters or {}


def matches(c: DocChunk, filters: Filters | None, groups: Sequence[str]) -> bool:
    """The in-memory version of the rule; atlas/index.py translates the same rule to SQL."""
    filters = check_filters(filters, groups)
    if not set(c.metadata.get("allowed_groups", [])) & set(groups):
        return False                                  # a chunk with no groups is visible to nobody
    scalars = {"applies_to": c.applies_to, "doc_id": c.doc_id, "source": c.metadata.get("source")}
    for key, value in filters.items():
        wanted = {value} if isinstance(value, str) else set(value)
        have = set(c.metadata.get(key) or []) if key in ARRAY_KEYS else {scalars[key]}
        if not wanted & have:
            return False
    return True


if __name__ == "__main__":          # offline, $0: what gets indexed, and who may read it
    chunks, records = build_corpus(), load_r1_records()
    by_source = Counter(c.metadata["source"] for c in chunks)
    print(f"chunks: {by_source['docs']} docs + {by_source['issue']} issue · R1 records: {len(records)}")
    first = next(c for c in chunks if c.metadata["source"] == "issue")
    print(first.metadata["allowed_groups"], first.header[:96])
