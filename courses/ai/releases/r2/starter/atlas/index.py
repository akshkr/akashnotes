# atlas/index.py: Days 26-27's pgvector Index (compact) + NEW array filters (error_codes, components).
# Install: uv add "psycopg[binary]" pgvector numpy · Env: DATABASE_URL, OPENAI_API_KEY
# Services: Postgres + pgvector from Day 26's compose.yaml (docker compose up -d)
from collections.abc import Callable, Sequence

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb

from atlas.config import DATABASE_URL, EMBED_DIM, EMBED_MODEL
from atlas.embed import embed
from atlas.ingest import ARRAY_KEYS, Filters, check_filters, embed_text
from atlas.schemas import DocChunk, Hit

TABLE_SQL = """CREATE TABLE IF NOT EXISTS {t} (
    id text PRIMARY KEY, doc_id text NOT NULL, position int NOT NULL, section text NOT NULL,
    applies_to text NOT NULL, header text NOT NULL, body text NOT NULL, metadata jsonb NOT NULL,
    source text NOT NULL, allowed_groups text[] NOT NULL, error_codes text[] NOT NULL,
    components text[] NOT NULL, embedding vector({dim}) NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', header || ' ' || body)) STORED);
CREATE INDEX IF NOT EXISTS {t}_hnsw ON {t} USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS {t}_tsv ON {t} USING gin (tsv);
CREATE INDEX IF NOT EXISTS {t}_acl ON {t} USING gin (allowed_groups);
CREATE INDEX IF NOT EXISTS {t}_codes ON {t} USING gin (error_codes);"""
COLS = "id, doc_id, position, section, applies_to, header, body, metadata"
WRITE_COLS = COLS + ", source, allowed_groups, error_codes, components, embedding"


def connect(url: str = DATABASE_URL) -> psycopg.Connection:
    conn = psycopg.connect(url, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")      # must exist before register_vector
    register_vector(conn)
    conn.execute("SET hnsw.iterative_scan = relaxed_order")  # filtered HNSW scans keep going (Day 26)
    return conn


def where_clause(filters: Filters | None, groups: Sequence[str]) -> tuple[str, dict]:
    """Day 27's ONE fragment for both arms. NEW: a list on an array column means "contains any"."""
    filters = check_filters(filters, groups)
    parts, params = ["allowed_groups && %(acl_groups)s::text[]"], {"acl_groups": list(groups)}
    for i, (key, value) in enumerate(sorted(filters.items())):
        if key in ARRAY_KEYS:
            parts.append(f"{key} && %(f{i})s::text[]")        # array overlap, like the ACL check
            params[f"f{i}"] = [value] if isinstance(value, str) else list(value)
        elif isinstance(value, str):
            parts.append(f"{key} = %(f{i})s")
            params[f"f{i}"] = value
        else:
            parts.append(f"{key} = ANY(%(f{i})s::text[])")
            params[f"f{i}"] = list(value)
    return " AND ".join(parts), params


class Index:
    """Durable chunk store with vector, keyword and hybrid search on Postgres + pgvector."""

    def __init__(self, conn: psycopg.Connection, *, table: str = "r2_chunks", dim: int = EMBED_DIM,
                 embed_fn: Callable[[Sequence[str]], np.ndarray] = embed, embed_model: str = EMBED_MODEL) -> None:
        if not table.isidentifier():
            raise ValueError(f"bad table name {table!r}")     # it is formatted into SQL below
        self.conn, self.t, self.dim, self.embed_fn, self.embed_model = conn, table, dim, embed_fn, embed_model

    def create(self) -> None:
        self.conn.execute(TABLE_SQL.format(t=self.t, dim=self.dim))

    def count(self) -> int:
        return self.conn.execute(f"SELECT count(*) FROM {self.t}").fetchone()[0]

    def upsert(self, chunks: Sequence[DocChunk]) -> int:
        """Day 26's idempotent write, compact: the embedding cache makes unchanged text free."""
        chunks = list(chunks)
        vectors = self.embed_fn([embed_text(c) for c in chunks])
        rows = [(c.id, c.doc_id, c.position, c.section, c.applies_to, c.header, c.text, Jsonb(c.metadata),
                 c.metadata["source"], c.metadata["allowed_groups"], c.metadata.get("error_codes") or [],
                 c.metadata.get("components") or [], v) for c, v in zip(chunks, vectors)]
        cols = WRITE_COLS.split(", ")
        sql = (f"INSERT INTO {self.t} ({WRITE_COLS}) VALUES ({', '.join(['%s'] * len(cols))}) "
               "ON CONFLICT (id) DO UPDATE SET " + ", ".join(f"{c} = EXCLUDED.{c}" for c in cols[1:]))
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.executemany(sql, rows)
            cur.execute(f"DELETE FROM {self.t} WHERE doc_id = ANY(%s) AND NOT id = ANY(%s)",
                        (sorted({c.doc_id for c in chunks}), [c.id for c in chunks]))   # stale chunks
        return len(rows)

    @staticmethod
    def _chunk(r) -> DocChunk:
        return DocChunk(id=r[0], doc_id=r[1], position=r[2], section=r[3], applies_to=r[4],
                        header=r[5], text=r[6], metadata=r[7])

    def _hits(self, sql: str, params: dict) -> list[Hit]:
        return [Hit(self._chunk(r), float(r[8])) for r in self.conn.execute(sql, params).fetchall()]

    def search(self, query: str, k: int = 5, *, filters: Filters | None = None,
               groups: Sequence[str] = ("public",)) -> list[Hit]:
        where, params = where_clause(filters, groups)
        return self._hits(f"""SELECT {COLS}, 1 - (embedding <=> %(q)s) FROM {self.t}
            WHERE {where} ORDER BY embedding <=> %(q)s LIMIT %(k)s""",
            {**params, "q": self.embed_fn([query])[0], "k": k})

    def keyword_search(self, query: str, k: int = 5, *, filters: Filters | None = None,
                       groups: Sequence[str] = ("public",)) -> list[Hit]:
        where, params = where_clause(filters, groups)
        return self._hits(f"""SELECT {COLS}, ts_rank_cd(tsv, query)
            FROM {self.t}, websearch_to_tsquery('english', %(text)s) AS query
            WHERE tsv @@ query AND {where} ORDER BY ts_rank_cd(tsv, query) DESC, id LIMIT %(k)s""",
            {**params, "text": query, "k": k})

    def hybrid_search(self, query: str, k: int = 5, *, filters: Filters | None = None,
                      groups: Sequence[str] = ("public",), candidates: int = 20, k_rrf: int = 60) -> list[Hit]:
        where, params = where_clause(filters, groups)    # pasted into BOTH arms, before each LIMIT
        sql = f"""
        WITH semantic AS (
            SELECT id, RANK() OVER (ORDER BY dist) AS rank FROM (
                SELECT id, embedding <=> %(q)s AS dist FROM {self.t}
                WHERE {where} ORDER BY embedding <=> %(q)s LIMIT %(n)s) AS nearest),
        keyword AS (
            SELECT id, RANK() OVER (ORDER BY ts_rank_cd(tsv, query) DESC) AS rank
            FROM {self.t}, websearch_to_tsquery('english', %(text)s) AS query
            WHERE tsv @@ query AND {where} ORDER BY ts_rank_cd(tsv, query) DESC LIMIT %(n)s),
        fused AS (
            SELECT COALESCE(s.id, kw.id) AS id, COALESCE(1.0 / (%(k_rrf)s + s.rank), 0.0)
                 + COALESCE(1.0 / (%(k_rrf)s + kw.rank), 0.0) AS rrf
            FROM semantic s FULL OUTER JOIN keyword kw ON s.id = kw.id)
        SELECT {COLS}, rrf::float8 FROM fused JOIN {self.t} USING (id) ORDER BY rrf DESC, id LIMIT %(k)s"""
        params |= {"q": self.embed_fn([query])[0], "text": query, "n": candidates, "k_rrf": k_rrf, "k": k}
        return self._hits(sql, params)

    def export_rows(self, groups: Sequence[str]) -> list[tuple[DocChunk, np.ndarray]]:
        """Chunks `groups` may read, with their vectors, for export_snapshot()."""
        where, params = where_clause(None, groups)
        rows = self.conn.execute(f"SELECT {COLS}, embedding FROM {self.t} WHERE {where} ORDER BY id", params)
        return [(self._chunk(r), r[8].to_numpy()) for r in rows.fetchall()]   # pgvector 0.5+ returns Vector
