# atlas/memory.py (Day 50, compact): SQLite store, brute-force cosine recall, near-duplicate skip,
# and Day 50's write rule: a note holding a key, a URL password or an email is refused.
# Install: uv add numpy · No key: hash_embed stands in for EMBED_MODEL (swap in Day 23's embed()).
import hashlib
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

UNSAFE = re.compile(r"sk-[\w-]{8,}|://[^\s/]*:[^\s@]+@|[\w.+-]+@[\w-]+\.\w+")  # Day 50's pattern check


@dataclass
class Memory:
    kind: str    # "fact" | "preference" | "episode"
    text: str
    source: str  # e.g. "issue:22", so you can forget everything from one source
    ts: float = field(default_factory=time.time)


def hash_embed(texts: list[str], dim: int = 256) -> np.ndarray:
    out = np.zeros((len(texts), dim), dtype=np.float32)
    for row, t in enumerate(texts):
        for w in re.findall(r"[a-z0-9]{3,}", t.lower()):
            out[row, int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms == 0, 1, norms)


class MemoryStore:
    def __init__(self, path: str | Path, *, embed_fn=hash_embed, dedupe_at: float = 0.85) -> None:
        self.path, self.embed, self.dedupe_at = Path(path), embed_fn, dedupe_at
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._sql("CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, kind TEXT, text TEXT, "
                  "source TEXT, ts REAL, vec BLOB)")

    def _sql(self, sql: str, *args) -> tuple[list, sqlite3.Cursor]:
        with closing(sqlite3.connect(self.path)) as db, db:  # second `with` commits
            cur = db.execute(sql, args)
            return cur.fetchall(), cur

    def remember(self, m: Memory) -> int | None:
        if UNSAFE.search(m.text):
            return None  # refuse: a key, a URL password or an email (real PII detection: Day 73)
        if any(score >= self.dedupe_at for _, score in self.recall(m.text, k=1)):
            return None  # near-duplicate: a re-run node writes nothing new
        vec = self.embed([m.text])[0].tobytes()
        return self._sql("INSERT INTO memories (kind, text, source, ts, vec) VALUES (?, ?, ?, ?, ?)",
                         m.kind, m.text, m.source, m.ts, vec)[1].lastrowid

    def recall(self, query: str, k: int = 3) -> list[tuple[Memory, float]]:
        rows, _ = self._sql("SELECT kind, text, source, ts, vec FROM memories")
        if not rows:
            return []
        scores = np.stack([np.frombuffer(r[4], dtype=np.float32) for r in rows]) @ self.embed([query])[0]
        return [(Memory(*rows[i][:4]), float(scores[i])) for i in np.argsort(-scores)[:k]]

    def forget(self, id: int) -> bool:
        return self._sql("DELETE FROM memories WHERE id = ?", id)[1].rowcount > 0

    def forget_source(self, source: str) -> int:  # e.g. every note from issue:176 once its fix proves wrong
        return self._sql("DELETE FROM memories WHERE source = ?", source)[1].rowcount
