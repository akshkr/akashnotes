# Vector Search with pgvector

Every restart re-embeds the 45 Orbit pages, because Atlas's search lives in memory. It also can't limit results to Orbit 3.x pages unless you write the filter loop yourself. A database already stores rows, survives restarts and filters with `WHERE`.

## The big picture

```mermaid
flowchart TD
    Q["Question: my task got executed two times"] -->|"embed (Day 23)"| V["Query vector"]
    T[("Table: one row per chunk, with a vector column")] --> S
    V --> S["SQL: ORDER BY distance to the query, LIMIT 3"]
    S --> R["The 3 closest chunks"]
```

Vector search is a plain table with one extra column. **pgvector** is a Postgres extension that adds a **vector column** (a fixed-length list of numbers) and **distance operators**, which say how far apart two vectors are. Search sorts the rows by distance to the question and keeps the top few.

> **Coming from Software Engineering?** A vector index (HNSW, step 3) is to `ORDER BY distance` what a B-tree is to `WHERE id = 5`, except that to be fast it may miss a few of the true nearest rows.

## How it works

### 1. Three rows by hand

The question "my task got executed two times" is the vector `[1, 0]`. Real embeddings from [Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md) have 1,536 numbers; these have 2 and length 1, so a chunk's similarity to `[1, 0]` is its first number. Cosine distance is 1 minus cosine similarity: 0 means the same direction, 1 means unrelated.

| Chunk | Vector | Similarity to `[1, 0]` | Distance |
|---|---|---|---|
| `troubleshooting-duplicates` | `[0.8, 0.6]` | 0.8 | 0.2 |
| `leases-and-heartbeats` | `[0.6, 0.8]` | 0.6 | 0.4 |
| `scheduling-cron` | `[0, 1]` | 0.0 | 1.0 |

Sorted by distance, `LIMIT 2` returns the duplicates page, then the leases page. That's the whole algorithm.

### 2. The table and the distance operator

The same three rows go into a table whose `embedding` column holds exactly 2 numbers. The query is the sort from step 1, written in SQL:

```sql
CREATE TABLE day26_chunks (id text PRIMARY KEY, doc_id text,
    applies_to text, body text, embedding vector(2));

SELECT doc_id, embedding <=> '[1,0]' AS distance
FROM day26_chunks ORDER BY distance LIMIT 2;
```

`<=>` is cosine distance; `<->` is straight-line distance and `<#>` is the negative dot product. Use `<=>`, because its score reads as 1 minus similarity. In Python, psycopg 3 sends and reads vectors once you call `register_vector(conn)`, and a selected vector comes back as a `pgvector.Vector`.

> **Watch out:** `operator does not exist: vector <=> double precision[]` means you passed a plain Python list, so wrap it in `Vector()`. `expected 2 dimensions, not 3` means the vector's size doesn't match the column, and `vector type not found in the database` means `register_vector` ran before `CREATE EXTENSION vector`.

### 3. An HNSW index to make it fast

```mermaid
flowchart TD
    Q["ORDER BY embedding <=> query LIMIT 3"] --> P{"HNSW index built with vector_cosine_ops?"}
    P -->|"no"| E["Exact scan: compare every row"]
    P -->|"yes"| H["Walk a graph of near neighbours"]
    E --> R["Top 3: always right, slow at millions of rows"]
    H --> R2["Top 3: fast, may miss a close row"]
```

An exact scan compares the question with every row. **HNSW** (hierarchical navigable small world) links each row to its near neighbours and hops along those links towards the question, so it checks only a small share of the rows. The index serves one operator: `vector_cosine_ops` matches `<=>`, and a query with a different operator skips it without warning. pgvector's other index, IVFFlat, groups rows into clusters and searches the closest few; build it after the data is loaded.

### 4. Upserts by content hash

```mermaid
flowchart TD
    C["A chunk from Day 25"] --> H["id = sha256 of doc_id and text"]
    H --> X{"id already in the table?"}
    X -->|"yes"| S["Skip the embedding: no cost"]
    X -->|"no"| E["Embed it"]
    S --> U["INSERT ... ON CONFLICT (id) DO UPDATE"]
    E --> U
    U -->|"after the last chunk"| D["DELETE rows whose ids no longer appear"]
```

The id is a hash of the text, so unchanged text keeps its id and costs nothing to re-ingest. An **upsert** (`INSERT … ON CONFLICT (id) DO UPDATE`) inserts new rows and refreshes fields such as `applies_to` on old ones. Ingesting twice leaves the table exactly as ingesting once did.

### 5. Filters by metadata

Add two more chunks: a 2.x page on `ORBIT_LEASE` at `[0.5, 0.87]` and the idempotency page at `[0.4, 0.92]`. A maintainer on Orbit 3.x adds `WHERE applies_to = ANY('{all,3.x}')`:

| Rank | No filter | Only `all` and `3.x` pages |
|---|---|---|
| 1 | `troubleshooting-duplicates`, 0.20 | `troubleshooting-duplicates`, 0.20 |
| 2 | `leases-and-heartbeats`, 0.40 | `leases-and-heartbeats`, 0.40 |
| 3 | `environment-variables-2x`, 0.50 | `idempotency`, 0.60 |

The 2.x page is close but useless to this maintainer, and the filter swaps it for the page they need.

## When to use it

| Situation | Pick |
|---|---|
| Your app runs Postgres, and chunks need filters, joins or transactions with other data | pgvector |
| A prototype with a few thousand chunks and no database yet | pgvector in Docker, or Day 23's in-memory search |
| Vectors outgrow one Postgres server, or search load slows the app's own queries | A dedicated vector database |

## The code

Start Postgres with the course's compose file, [`compose.yaml` in the R2 folder](../../releases/r2/solution/compose.yaml): run `docker compose up -d` in that folder. The [Docker & compose primer](../../Appendix_Primers/A08_docker_compose.md) explains it, and the [SQL & Postgres primer](../../Appendix_Primers/A07_sql_postgres.md) covers the SQL.

```python
# script_id: day_026_pgvector_search/top_three
# run: needs service (Postgres) · uv add "psycopg[binary]" pgvector
import hashlib
import os

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector

URL = os.environ.get(
    "DATABASE_URL", "postgresql://atlas:atlas@localhost:5432/atlas")
# stand-in: Day 23 embeds each chunk as 1,536 numbers; these have 2
CHUNKS = [
    ("troubleshooting-duplicates", "all",
     "Orbit delivers jobs at least once.", [0.8, 0.6]),
    ("leases-and-heartbeats", "all",
     "Leases are the main reason a job can run twice.", [0.6, 0.8]),
    ("environment-variables-2x", "2.x",
     "Raise ORBIT_LEASE if jobs run longer than the lease.", [0.5, 0.87]),
    ("idempotency", "all",
     'Idempotency makes "more than once" harmless.', [0.4, 0.92]),
    ("scheduling-cron", "all",
     "Use app.schedule to run a job on a cron schedule.", [0.0, 1.0]),
]
QUESTION = Vector([1.0, 0.0])  # "my task got executed two times"
TOP_3 = """SELECT doc_id, embedding <=> %s AS distance FROM day26_chunks
    WHERE applies_to = ANY(%s) ORDER BY distance LIMIT 3"""
UPSERT = """INSERT INTO day26_chunks VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (id) DO UPDATE SET applies_to = EXCLUDED.applies_to"""


def chunk_id(doc_id: str, body: str) -> str:  # same text, same id
    return hashlib.sha256(f"{doc_id}\n{body}".encode()).hexdigest()[:16]


with psycopg.connect(URL, autocommit=True) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)  # only after the extension exists
    conn.execute("""CREATE TABLE IF NOT EXISTS day26_chunks (
        id text PRIMARY KEY, doc_id text, applies_to text,
        body text, embedding vector(2))""")
    conn.execute("""CREATE INDEX IF NOT EXISTS day26_hnsw ON day26_chunks
        USING hnsw (embedding vector_cosine_ops)""")
    for doc_id, applies_to, body, vec in CHUNKS:
        row = (chunk_id(doc_id, body), doc_id, applies_to, body, Vector(vec))
        conn.execute(UPSERT, row)
    count = conn.execute("SELECT count(*) FROM day26_chunks").fetchone()[0]
    print("rows:", count)
    for versions in (["all", "2.x", "3.x"], ["all", "3.x"]):
        print("applies_to in", versions)
        for doc_id, distance in conn.execute(TOP_3, (QUESTION, versions)):
            print(f"  {distance:.2f}  {doc_id}")
```

```text
Output pending: filled from a recorded run.
```

Look for `rows: 5` and two top-3 lists that match the table in step 5: the filter swaps the 2.x page for `idempotency`. Run it again and the count stays at 5, because each id comes from its text.

## Quick check

```toy quiz
{"questions": [
  {"q": "A pgvector query with ORDER BY embedding <-> query (straight-line distance) runs as slowly as a full scan, though the table has an HNSW index built with vector_cosine_ops. What's the likely cause?",
   "options": ["The table needs VACUUM", "The index serves only <=>, so Postgres can't use it for <->", "HNSW indexes only work on tables over a million rows"],
   "answer": 1, "why": "An HNSW index serves one operator, fixed when it's built: vector_cosine_ops serves <=> (cosine distance). Query with <=>, or rebuild the index with vector_l2_ops."},
  {"q": "A docs ingest gives each chunk an id that's a hash of its text. It embeds only ids it hasn't stored, then upserts on the id. You run the ingest twice on unchanged docs. What happens the second time?",
   "options": ["Every chunk is embedded and inserted again as a duplicate row", "Nothing changes: every id is already in the table, so no text is re-embedded", "The ingest fails on the primary key"],
   "answer": 1, "why": "Same text, same id. An id that's already stored means the chunk is already embedded, so it can be skipped."},
  {"q": "A maintainer on version 3.x gets a 2.x page as their top search hit. What's the cleanest fix in a pgvector search?",
   "options": ["Embed the question again with a bigger model", "Add WHERE applies_to = ANY('{all,3.x}') to the query", "Delete the 2.x pages from the table"],
   "answer": 1, "why": "The table holds metadata next to each vector, so a plain WHERE clause narrows the search. Other users may still need the 2.x pages."}
]}
```

<details><summary>Go deeper: filters on an HNSW index</summary>

HNSW collects a fixed number of candidates, then applies your `WHERE` clause. That number is `hnsw.ef_search`, 40 by default. If only 1 row in 10 matches the filter, about 4 of the 40 candidates survive, and `LIMIT 10` returns 4 rows with no error.

Two settings help:

- `SET hnsw.ef_search = 100` collects more candidates, which costs a little speed.
- `SET hnsw.iterative_scan = relaxed_order` (pgvector 0.8 and later) keeps scanning until the `LIMIT` is filled. Rows can come back slightly out of order, so sort the results again by distance.

`SET` lasts for the whole session. `SET LOCAL` inside a transaction resets at commit, which is safer on a pooled connection. The R2 release turns on iterative scans when it connects.

One limit: HNSW can index a `vector` column only if each vector has at most 2,000 numbers. For `text-embedding-3-large`'s 3,072, use a `halfvec(3072)` column, which stores each number in half the space, or ask the API for `dimensions=1536`.

</details>

## Next

Vectors blur exact strings such as `ORB-1301`, and those are what users paste; [Day 27: Hybrid Search: Keywords + Vectors](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md) adds a keyword search next to this one.
