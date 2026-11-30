# atlas/index_migration.py: re-embed Atlas's index with zero downtime (expand → migrate → contract).
# Install: uv add numpy     Data: ORBIT_DATA/docs/*.md, ORBIT_DATA/eval/retrieval_queries.jsonl
# Runs offline on SQLite + NumPy with a fake embedder. Production: the same steps on Postgres + pgvector
# with openai_embed() (below); the function signatures don't change.
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))


@dataclass(frozen=True)
class IndexVersion:
    name: str
    embed_model: str
    dims: int
    table: str


INDEX_VERSIONS = {
    "v1": IndexVersion("v1", "text-embedding-3-small", 1536, "chunks_v1"),
    "v2": IndexVersion("v2", "text-embedding-3-large", 1024, "chunks_v2"),   # dimensions=1024: HNSW-friendly
}
Embedder = Callable[[list[str], IndexVersion], np.ndarray]


def fake_embed(texts: list[str], v: IndexVersion) -> np.ndarray:
    """Offline stand-in: hashed bag of words seeded by the model name. Tests mechanics, not quality."""
    out = np.zeros((len(texts), v.dims), dtype=np.float32)
    for i, text in enumerate(texts):
        words = text.lower().split() if v.name == "v1" else re.findall(r"[a-z0-9_]+", text.lower())
        for w in words:
            h = int.from_bytes(hashlib.sha256(f"{v.embed_model}:{w}".encode()).digest()[:8], "little")
            out[i, h % v.dims] += 1.0 if h >> 63 else -1.0
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def chunk(doc_id: str, text: str, max_chars: int = 1200) -> list[dict]:
    """Compact Day 25 chunker: paragraphs packed up to max_chars; ids stay the same in every version."""
    parts, buf = [], ""
    for para in text.split("\n\n"):
        if buf and len(buf) + len(para) > max_chars:
            parts, buf = [*parts, buf], ""
        buf = f"{buf}\n\n{para}" if buf else para
    parts += [buf] if buf else []
    return [{"id": f"{doc_id}#{i}", "doc_id": doc_id, "body": p,
             "hash": hashlib.sha256(p.encode()).hexdigest()[:16]} for i, p in enumerate(parts)]


def open_db(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=5, isolation_level=None, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")               # readers keep reading while cutover writes
    conn.execute("CREATE TABLE IF NOT EXISTS index_meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS index_events (at TEXT, actor TEXT, event TEXT)")
    return conn


def create_version(conn: sqlite3.Connection, v: IndexVersion) -> None:
    """Expand: a new table beside the old one. Nothing reads it yet."""
    conn.execute(f"CREATE TABLE IF NOT EXISTS {v.table} (id TEXT PRIMARY KEY, doc_id TEXT NOT NULL,"
                 " body TEXT NOT NULL, content_hash TEXT NOT NULL, embedding BLOB NOT NULL)")


def upsert(conn: sqlite3.Connection, v: IndexVersion, chunks: list[dict], embed: Embedder) -> None:
    vecs = embed([c["body"] for c in chunks], v)
    conn.executemany(f"INSERT INTO {v.table} VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET"
                     " body=excluded.body, content_hash=excluded.content_hash, embedding=excluded.embedding",
                     [(c["id"], c["doc_id"], c["body"], c["hash"], vec.astype(np.float32).tobytes())
                      for c, vec in zip(chunks, vecs)])


def dual_write(conn: sqlite3.Connection, chunk: dict, versions: list[IndexVersion], embed: Embedder) -> None:
    """Ingest writes every live version during a migration, so the backfill never falls behind."""
    for v in versions:
        upsert(conn, v, [chunk], embed)

@dataclass
class BackfillReport:
    copied: int
    skipped: int
    seconds: float


def backfill(conn: sqlite3.Connection, src: IndexVersion, dst: IndexVersion, embed: Embedder, *,
             batch: int = 100, pause_s: float = 0.0) -> BackfillReport:
    """Re-embed every src row that dst lacks or holds stale. Idempotent: rerun it after a crash."""
    start = time.monotonic()
    have = dict(conn.execute(f"SELECT id, content_hash FROM {dst.table}").fetchall())
    rows = conn.execute(f"SELECT id, doc_id, body, content_hash FROM {src.table} ORDER BY id").fetchall()
    todo = [r for r in rows if have.get(r[0]) != r[3]]
    for i in range(0, len(todo), batch):
        part = [{"id": r[0], "doc_id": r[1], "body": r[2], "hash": r[3]} for r in todo[i:i + batch]]
        upsert(conn, dst, part, embed)
        print(f"  backfill {dst.name}: {len(rows) - len(todo) + i + len(part)}/{len(rows)} rows")
        time.sleep(pause_s)                     # stay under the embeddings TPM (tokens-per-minute) limit
    return BackfillReport(len(todo), len(rows) - len(todo), round(time.monotonic() - start, 2))


def parity(conn: sqlite3.Connection, a: IndexVersion, b: IndexVersion) -> dict[str, int]:
    """Row diff by id + content hash. Cutover needs missing == stale == extra == 0."""
    ra = dict(conn.execute(f"SELECT id, content_hash FROM {a.table}").fetchall())
    rb = dict(conn.execute(f"SELECT id, content_hash FROM {b.table}").fetchall())
    return {f"rows_{a.name}": len(ra), f"rows_{b.name}": len(rb),
            "missing": len(ra.keys() - rb.keys()), "extra": len(rb.keys() - ra.keys()),
            "stale": sum(ra[k] != rb[k] for k in ra.keys() & rb.keys())}

def search(conn: sqlite3.Connection, v: IndexVersion, query: str, embed: Embedder, k: int = 5) -> list[str]:
    """Top-k doc ids by cosine. Brute force suits ~500 rows; pgvector uses its HNSW index instead."""
    rows = conn.execute(f"SELECT doc_id, embedding FROM {v.table}").fetchall()
    if not rows:
        return []                              # the silent-empty case: alert on it (zero-chunk share)
    m = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), v.dims)
    out: list[str] = []
    for i in np.argsort(-(m @ embed([query], v)[0])):
        if rows[i][0] not in out:
            out.append(rows[i][0])
        if len(out) == k:
            break
    return out


def compare_versions(conn: sqlite3.Connection, a: IndexVersion, b: IndexVersion, queries: list[dict],
                     embed: Embedder) -> dict[str, dict[str, float]]:
    """Shadow read: the same queries against both versions, Day 29 metrics. Users still see only `a`."""
    report = {}
    for v in (a, b):
        recall, rr, ms = [], [], []
        for q in queries:
            t0 = time.perf_counter()
            got, rel = search(conn, v, q["query"], embed), set(q["relevant_doc_ids"])
            ms.append((time.perf_counter() - t0) * 1000)
            recall.append(len(rel & set(got)) / len(rel))
            rr.append(next((1 / (i + 1) for i, d in enumerate(got) if d in rel), 0.0))
        report[v.name] = {"recall@5": round(float(np.mean(recall)), 3), "mrr": round(float(np.mean(rr)), 3),
                          "p95_ms": round(float(np.percentile(ms, 95)), 1)}
    return report

class CutoverRefused(RuntimeError):
    pass


def active_version(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM index_meta WHERE key = 'active'").fetchone()
    return row[0] if row else "v1"


def resolve_version(conn: sqlite3.Connection, override: str | None) -> IndexVersion:
    """Per request: the ops override (Overrides.index_version) wins, then the DB pointer."""
    return INDEX_VERSIONS[override or active_version(conn)]


def cutover(conn: sqlite3.Connection, name: str, *, actor: str,
            gate: Callable[[], str | None] | None = None) -> None:
    """Atomically repoint reads. Refuses unless the target matches the current version row for row."""
    cur = INDEX_VERSIONS[active_version(conn)]
    p = parity(conn, cur, INDEX_VERSIONS[name])
    if p["missing"] or p["stale"] or p["extra"]:
        raise CutoverRefused(f"{name} is not in parity with {cur.name}: {p}")
    if gate and (why := gate()):                # e.g. an eval gate
        raise CutoverRefused(why)
    upsert_meta = "INSERT INTO index_meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value"
    conn.execute("BEGIN IMMEDIATE")
    conn.execute(upsert_meta, ("previous", cur.name))
    conn.execute(upsert_meta, ("active", name))
    conn.execute("INSERT INTO index_events VALUES (?, ?, ?)",
                 (datetime.now(timezone.utc).isoformat(timespec="seconds"), actor, f"cutover {cur.name} -> {name}"))
    conn.execute("COMMIT")
    print(f"cutover {cur.name} -> {name} by {actor}; rollback = cutover(conn, {cur.name!r}, actor=...)")


def contract(conn: sqlite3.Connection, old: IndexVersion, *, actor: str) -> None:
    """After the bake window: stop dual-writing `old` in ingest first, then drop it."""
    assert active_version(conn) != old.name, "never drop the version that is serving"
    conn.execute(f"DROP TABLE {old.table}")
    conn.execute("INSERT INTO index_events VALUES (datetime('now'), ?, ?)", (actor, f"contract: dropped {old.name}"))

def load_docs() -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted((DATA_DIR / "docs").glob("*.md"))}


# The real embedder (same signature as fake_embed). Env: OPENAI_API_KEY. Install: uv add "openai>=3.46,<4" numpy
@functools.cache
def _embed_client():
    from openai import OpenAI
    return OpenAI()                                   # built on first use: importing this module needs no key


def openai_embed(texts: list[str], v) -> np.ndarray:  # v: IndexVersion (uses .embed_model and .dims)
    """Passes v.dims as `dimensions=`, so a 3-large index stays under pgvector's 2,000-dim HNSW limit."""
    vectors: list[list[float]] = []
    for i in range(0, len(texts), 256):               # several small requests; each input ≤ 8,192 tokens
        resp = _embed_client().embeddings.create(model=v.embed_model, input=texts[i:i + 256], dimensions=v.dims)
        vectors += [d.embedding for d in resp.data]
    return np.asarray(vectors, dtype=np.float32)


if __name__ == "__main__":
    import tempfile
    v1, v2 = INDEX_VERSIONS["v1"], INDEX_VERSIONS["v2"]
    conn = open_db(Path(tempfile.mkdtemp()) / "atlas_index.db")
    docs = load_docs()
    create_version(conn, v1)
    upsert(conn, v1, [c for d, text in docs.items() for c in chunk(d, text)], fake_embed)   # the serving index
    create_version(conn, v2)                                                    # 1 expand
    try:
        cutover(conn, "v2", actor="oncall")                                     # the 02:10 mistake
    except CutoverRefused as exc:
        print("refused:", str(exc)[:96])
    edited = chunk("faq", docs["faq"] + "\n\nQ: Does 3.2.1 change leases? A: No.")[-1]
    dual_write(conn, edited, [v1, v2], fake_embed)                              # 2 a doc edit lands in both
    print(backfill(conn, v1, v2, fake_embed, batch=200))                        # 3 backfill
    print(parity(conn, v1, v2))                                                 # 4a parity
    queries = [json.loads(line) for line in (DATA_DIR / "eval" / "retrieval_queries.jsonl").open()]
    for name, metrics in compare_versions(conn, v1, v2, queries, fake_embed).items():   # 4b shadow read
        print(f"  {name}: {metrics}")
    cutover(conn, "v2", actor="oncall")                                         # 5 cutover; 6 bake begins
    print("serving:", resolve_version(conn, None).name, "| with override:", resolve_version(conn, "v1").name)
