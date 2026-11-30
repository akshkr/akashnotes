# atlas/memory_index.py: Days 26-27's in-RAM index (numpy + stdlib BM25 + RRF + ACL), plus NEW
# export_snapshot() / MemoryIndex.load_snapshot(). No psycopg import. Install: uv add numpy
import json
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from atlas.config import EMBED_MODEL
from atlas.embed import embed
from atlas.ingest import Filters, embed_text, matches
from atlas.schemas import DocChunk, Hit

Embedder = Callable[[Sequence[str]], np.ndarray]


def tokenize(text: str) -> list[str]:
    """Day 27: keep `orb-1202` and `max_payload_kb` whole AND add their parts."""
    tokens: list[str] = []
    for word in re.findall(r"\w+(?:[-.]\w+)*", text.lower()):
        parts = [p for p in re.split(r"[-._]", word) if p]
        tokens += [word] + (parts if len(parts) > 1 else [])
    return tokens


class BM25:
    """Day 27: Okapi BM25 with Lucene-style IDF (never negative), k1 = 1.5, b = 0.75."""

    def __init__(self, texts: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = [Counter(tokenize(t)) for t in texts]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lens) / max(len(self.lens), 1)
        df = Counter(term for d in self.docs for term in d)
        self.idf = {t: math.log(1 + (len(self.docs) - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def scores(self, query: str) -> list[float]:
        terms = set(tokenize(query))
        return [sum(self.idf[t] * d[t] * (self.k1 + 1) / (d[t] + self.k1 * (1 - self.b + self.b * n / self.avg))
                    for t in terms & d.keys()) for d, n in zip(self.docs, self.lens)]


def rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Day 27: reciprocal rank fusion. Ties break on id, so results are deterministic."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


class MemoryIndex:
    """Same search API as the pgvector Index: both satisfy SearchIndex in atlas/rag.py."""

    def __init__(self, embed_fn: Embedder = embed, *, embed_model: str = EMBED_MODEL) -> None:
        self.embed_fn, self.embed_model = embed_fn, embed_model
        self.chunks: dict[str, DocChunk] = {}
        self.vectors: dict[str, np.ndarray] = {}
        self.rows: list[DocChunk] = []
        self.bm25 = BM25([])

    def upsert(self, chunks: Sequence[DocChunk], vectors: np.ndarray | None = None) -> int:
        """Insert or replace by id. Passing `vectors` (load_snapshot does) skips embedding."""
        chunks = list(chunks)
        if vectors is None:
            vectors = self.embed_fn([embed_text(c) for c in chunks]) if chunks else np.zeros((0, 1))
        self.chunks.update({c.id: c for c in chunks})
        self.vectors.update({c.id: np.asarray(v, dtype=np.float32) for c, v in zip(chunks, vectors)})
        self.rows = list(self.chunks.values())
        self.bm25 = BM25([embed_text(c) for c in self.rows])   # IDF is corpus-wide: rebuild after writes
        return len(chunks)

    def count(self) -> int:
        return len(self.rows)

    def export_rows(self, groups: Sequence[str]) -> list[tuple[DocChunk, np.ndarray]]:
        return [(c, self.vectors[c.id]) for c in self.rows if matches(c, None, groups)]

    def search(self, query: str, k: int = 5, *, filters: Filters | None = None,
               groups: Sequence[str] = ("public",)) -> list[Hit]:
        allowed = [c for c in self.rows if matches(c, filters, groups)]   # filter BEFORE ranking (Day 27)
        if not allowed:
            return []
        sims = np.stack([self.vectors[c.id] for c in allowed]) @ self.embed_fn([query])[0]
        return [Hit(allowed[i], float(sims[i])) for i in np.argsort(-sims)[:k]]

    def keyword_search(self, query: str, k: int = 5, *, filters: Filters | None = None,
                       groups: Sequence[str] = ("public",)) -> list[Hit]:
        scores = self.bm25.scores(query)
        ranked = sorted((i for i, c in enumerate(self.rows) if scores[i] > 0 and matches(c, filters, groups)),
                        key=lambda i: -scores[i])
        return [Hit(self.rows[i], scores[i]) for i in ranked[:k]]

    def hybrid_search(self, query: str, k: int = 5, *, filters: Filters | None = None,
                      groups: Sequence[str] = ("public",), candidates: int = 20, k_rrf: int = 60) -> list[Hit]:
        arms = [self.search(query, candidates, filters=filters, groups=groups),
                self.keyword_search(query, candidates, filters=filters, groups=groups)]
        fused = rrf([[h.chunk.id for h in arm] for arm in arms], k=k_rrf)
        return [Hit(self.chunks[cid], score) for cid, score in fused[:k]]

    @classmethod
    def load_snapshot(cls, path: Path, *, embed_fn: Embedder = embed, embed_model: str = EMBED_MODEL) -> "MemoryIndex":
        """NEW: rebuild an index from export_snapshot() output without embedding anything."""
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        if manifest["embed_model"] != embed_model:        # vectors from another model are noise (Day 23)
            raise ValueError(f"snapshot embedded with {manifest['embed_model']!r}, not {embed_model!r}")
        lines = (path / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        index = cls(embed_fn, embed_model=embed_model)
        index.upsert([DocChunk.model_validate_json(line) for line in lines], np.load(path / "vectors.npy"))
        return index


def export_snapshot(index, path: Path, *, groups: Sequence[str] = ("public",)) -> int:
    """NEW: write only what `groups` may read. The public demo loads this folder and nothing else."""
    rows = index.export_rows(groups)                    # Index and MemoryIndex both provide it
    path.mkdir(parents=True, exist_ok=True)
    (path / "chunks.jsonl").write_text("".join(c.model_dump_json() + "\n" for c, _ in rows), encoding="utf-8")
    np.save(path / "vectors.npy", np.stack([v for _, v in rows]) if rows else np.zeros((0, 1), np.float32))
    manifest = {"embed_model": index.embed_model, "groups": list(groups), "chunks": len(rows)}
    (path / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return len(rows)


if __name__ == "__main__":          # offline with hashed vectors: $0, no key
    import tempfile

    from atlas.embed import hash_embed
    from atlas.ingest import build_corpus

    index = MemoryIndex(hash_embed, embed_model="hash")
    index.upsert(build_corpus())
    for who, groups in {"anonymous": ("public",), "maintainer": ("public", "maintainers")}.items():
        print(f"{who:10}", [h.chunk.doc_id for h in index.hybrid_search("redis reconnect storm", k=4, groups=groups)])
    snap = Path(tempfile.mkdtemp()) / "public"
    n = export_snapshot(index, snap)
    print(f"snapshot: {n} public chunks · reloaded {MemoryIndex.load_snapshot(snap, embed_fn=hash_embed, embed_model='hash').count()}")
