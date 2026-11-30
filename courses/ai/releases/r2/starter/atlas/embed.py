# atlas/embed.py: Day 23's batched, cached, normalized embed() (compact) + an offline hash_embed().
# Install: uv add "openai>=3.46,<4" numpy · Env: OPENAI_API_KEY (real embeddings only)
import hashlib
import re
import sqlite3
import threading
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np

from atlas.config import EMBED_MODEL, EMBED_PRICES_PER_1M
from atlas.llm import get_client


class EmbedMeter:
    """Embeddings bill input tokens only (Day 23), so they get their own meter."""

    def __init__(self) -> None:
        self.tokens, self.usd = 0, 0.0

    def record(self, usage, model: str) -> None:
        self.tokens += usage.prompt_tokens
        self.usd += usage.prompt_tokens * EMBED_PRICES_PER_1M.get(model, 0.0) / 1_000_000


meter = EmbedMeter()


class EmbeddingCache:
    """Day 23's SQLite memo, same file and key, shared by threads (UI, eval runner)."""

    def __init__(self, path: Path = Path(".cache/embeddings.sqlite")) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db, self.lock = sqlite3.connect(path, check_same_thread=False), threading.Lock()
        self.db.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, model TEXT, dims INTEGER, vec BLOB)")

    @staticmethod
    def key(model: str, text: str) -> str:
        return hashlib.sha256(f"{model}|None|{text}".encode()).hexdigest()   # Day 23's key, dimensions=None

    def get(self, model: str, text: str) -> np.ndarray | None:
        with self.lock:
            row = self.db.execute("SELECT vec FROM emb WHERE key = ?", (self.key(model, text),)).fetchone()
        return None if row is None else np.frombuffer(row[0], dtype=np.float32)

    def put_many(self, model: str, items: list[tuple[str, np.ndarray]]) -> None:
        with self.lock:
            self.db.executemany("INSERT OR REPLACE INTO emb VALUES (?, ?, ?, ?)",
                                [(self.key(model, t), model, None, v.astype(np.float32).tobytes()) for t, v in items])
            self.db.commit()


@lru_cache(maxsize=1)
def default_cache() -> EmbeddingCache:
    return EmbeddingCache()


def embed(texts: Sequence[str], *, model: str = EMBED_MODEL, batch_size: int = 256,
          cache: EmbeddingCache | None = None) -> np.ndarray:
    """(n, d) float32 unit vectors, row i for texts[i]. Cached rows cost $0, so re-runs are free."""
    texts, cache = list(texts), cache or default_cache()
    if any(not t.strip() for t in texts):
        raise ValueError("blank text in embed() input; filter it out first")
    out = [cache.get(model, t) for t in texts]
    todo = [i for i, v in enumerate(out) if v is None]
    for start in range(0, len(todo), batch_size):
        idx = todo[start:start + batch_size]
        resp = get_client().embeddings.create(model=model, input=[texts[i] for i in idx])
        meter.record(resp.usage, model)
        fresh = []
        for d in sorted(resp.data, key=lambda d: d.index):
            v = np.asarray(d.embedding, dtype=np.float32)
            out[idx[d.index]] = v = v / np.linalg.norm(v)
            fresh.append((texts[idx[d.index]], v))
        cache.put_many(model, fresh)
    return np.vstack(out)


def hash_embed(texts: Sequence[str], dim: int = 256) -> np.ndarray:
    """Offline stand-in for tests: a hashed bag of words. Not semantic, so never report numbers from it."""
    out = np.zeros((len(texts), dim), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"\w+", text.lower()):
            out[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % dim] += 1.0
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms == 0, 1.0, norms)
