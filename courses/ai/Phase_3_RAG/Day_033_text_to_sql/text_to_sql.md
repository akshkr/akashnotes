# RAG over Structured Data: Text-to-SQL, Tables & Graphs

Ask Atlas how many broker-redis bugs were filed since 3.1.0, and it can only count to five. Retrieval hands the
model five chunks, but the answer is seven, and no chunk holds it: it's a count over all 240 issues in Orbit's
SQLite database, `orbit.db`.

## The big picture

```mermaid
flowchart TD
    Q["Question: how many, which, list"] --> M["Model writes SQL (structured output)"]
    S["Schema: tables and columns"] --> M
    M -->|"a SQL draft"| E["Safe executor: check, read-only, limits"]
    E -->|"refused"| N["I can't answer that safely"]
    E -->|"rows"| A["Model answers from the rows"]
    A --> U["Answer, with the SQL shown"]
```

**Text-to-SQL** means the model turns a question into a SQL query and your code runs it. The model knows SQL,
but not your **schema** (the tables and columns), so the prompt carries it. The query is untrusted, so it runs
only through a **safe executor**: code that checks it and runs it on a connection that can't change anything.

> **Coming from Software Engineering?** Treat the model like a web form that sends raw SQL. You'd give that form
> a read-only account with a timeout, never the app's own credentials.

## How it works

### 1. Write the query by hand

Before any model, write the answer yourself (the [SQL primer](../../Appendix_Primers/A07_sql_postgres.md) covers
joins). It shows what the model has to work out, and it's the gold answer you grade drafts against.

```sql
SELECT COUNT(*)
FROM issues AS i
JOIN issue_labels AS il ON il.issue_id = i.id
JOIN labels AS l ON l.id = il.label_id
WHERE l.name = 'comp:broker-redis'
  AND i.type = 'bug'
  AND i.created_at >= (SELECT released_on FROM releases
                       WHERE version = '3.1.0')
```

It returns 7. Two judgment calls hide in it: a component is a label in a join table, and "since 3.1.0" means
created on or after that release's date, 2026-06-01. The model must make the same calls, so the schema you send
spells both out.

### 2. Get the SQL as structured output

Send the schema and the question, and ask for a `SQLDraft` with
[Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)'s structured
outputs. The SQL arrives in its own field, so nothing is scraped out of prose. `reasoning` comes first, so the
model plans before it writes the query.

```text
instructions:  Write one SQLite SELECT for this schema:
               issues(id, title, state, type, severity, orbit_version, created_at)
               labels(id, name)  -- a component is a label: name = 'comp:broker-redis'
               issue_labels(issue_id, label_id)
               releases(version, released_on)  -- dates are ISO text: '2026-06-01'
input:         How many bugs were filed against broker-redis since 3.1.0?
output:        {"reasoning": "Bugs labelled comp:broker-redis, created on or after
                3.1.0's release date.", "sql": "SELECT COUNT(*) FROM issues AS i ..."}
```

The draft is typed and plausible, and still untrusted. Ask the same call to "close issue 224" and it may come
back as an `UPDATE`.

### 3. Run it through a safe executor

The executor has four layers. The **check** parses the SQL with sqlglot (a SQL parser) and accepts exactly one
`SELECT` with no write inside it. The connection enforces the rest: read-only mode, no `ATTACH` (which opens a
second database file), and limits of 50 rows and 2 seconds. Here's what stopped each hostile draft when run on
`orbit.db`:

| The draft | Stopped by |
|---|---|
| `DELETE FROM issues WHERE duplicate_of IS NOT NULL` | the check; read-only mode too (`attempt to write a readonly database`) |
| `WITH x AS (DELETE … RETURNING *) SELECT * FROM x` | the check, which finds the `DELETE` inside |
| `ATTACH DATABASE 'evil.db' AS evil` | the check; the attach limit too. Read-only alone let it create `evil.db` |
| A `COUNT(*)` over a cross join of `comments` with itself, four times | only the time limit (`interrupted` after 2 seconds) |
| `SELECT id FROM comments` (504 rows) | the row limit: 50 rows come back |

The layers cover each other's gaps. The check can't see how slow a query is, and read-only alone still lets
`ATTACH` create a file next to your app.

> **Watch out:** Open the file with `uri=True`. Without it, many Python builds read `file:orbit.db?mode=ro` as a
> plain file name and create a new, writable database under that name.

### 4. Answer from the rows

A second call turns the rows into a sentence. Show the SQL beside the answer, so a maintainer can paste it into
`sqlite3` and check it.

```text
instructions:  Answer in one sentence, using only these rows.
input:         Question: How many bugs were filed against broker-redis since 3.1.0?
               Rows: [(7,)]
output:        Seven broker-redis bugs were filed since 3.1.0.
```

Rows are data, not instructions. An issue title is text anyone on the internet wrote, and
[Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) shows how such text
can carry orders.

## When to use it

| The question | Use |
|---|---|
| "How do I…", "why does…": the answer is in prose | RAG ([Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md)) |
| "How many", "which has the most", "list the ones that": the answer is in a database | Text-to-SQL |
| The same count, asked every week | A fixed query tool the model fills in ([Day 35](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md)) |

A table inside a doc page, like Orbit's configuration reference, is table QA. Paste it into the prompt if it's
small; to count or sort it, load it into SQLite and use the same executor.

## The code

```python
# script_id: day_033_text_to_sql/ask_sql
# run: needs key · uv add "openai>=3.46,<4" pydantic "sqlglot>=30,<31"
import os
import sqlite3
import time
from pathlib import Path

import sqlglot
import sqlglot.expressions as exp
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
DB = (DATA_DIR / "issues/orbit.db").resolve()
SCHEMA = """issues(id, title, state, type, severity, orbit_version, created_at)
labels(id, name)  -- a component is a label: name = 'comp:broker-redis'
issue_labels(issue_id, label_id)
releases(version, released_on)  -- dates are ISO text: '2026-06-01'"""
WRITES = (exp.Insert, exp.Update, exp.Delete, exp.Merge)  # even inside a WITH

class SQLDraft(BaseModel):
    reasoning: str  # first, so the model plans before it writes
    sql: str

def check(sql: str) -> str:  # one SELECT, with no write inside it
    stmts = sqlglot.parse(sql, read="sqlite")
    if len(stmts) != 1 or not isinstance(stmts[0], exp.Query):
        raise ValueError("exactly one SELECT is allowed")
    if stmts[0].find(*WRITES):
        raise ValueError("a write is hidden inside the query")
    return sql

def run(sql: str, max_rows: int = 50) -> list[tuple]:
    conn = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)  # read-only
    conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)  # no ATTACH
    deadline = time.monotonic() + 2  # limits: 2 seconds, max_rows rows
    conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    return conn.execute(sql).fetchmany(max_rows)

def ask_sql(question: str) -> str:
    client = OpenAI()
    draft = client.responses.parse(
        model=MODEL, text_format=SQLDraft, input=question,
        instructions=f"Write one SQLite SELECT for this schema:\n{SCHEMA}",
    ).output_parsed or SQLDraft(reasoning="refused", sql="")  # Day 16
    print("SQL:  ", draft.sql or "(none)")
    try:
        rows = run(check(draft.sql))
    except (ValueError, sqlglot.errors.SqlglotError, sqlite3.Error) as e:
        print("check: refused:", e)
        return "I can't answer that with a read-only query."
    print("check: passed · rows:", rows)
    return client.responses.create(
        model=MODEL, input=f"Question: {question}\nRows: {rows}",
        instructions="Answer in one sentence, using only these rows.",
    ).output_text

print("Answer:", ask_sql(
    "How many bugs were filed against broker-redis since 3.1.0?"))
```

```text
Output pending: filled from a recorded run.
```

Look for the SQL, `check: passed` with a count of 7 (step 1's gold answer), and a one-sentence answer. Then ask
it to "close issue 224": an `UPDATE` draft is refused, and a `SELECT` draft can't change the file.

Cost: well under $0.01 on gpt-6-luna, two calls of a few hundred tokens each at $0.10 per 1M input and $0.50 per
1M output tokens (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A RAG assistant answers \"How many open bugs does Orbit have?\" with 5, whatever the real number. What's the likely cause?",
   "options": ["The embedding model is too small", "It counts the five chunks retrieval returned, not the database's rows", "The chunks are too long"],
   "answer": 1, "why": "A count over all rows lives in no single chunk. Counting and filtering are database work: have the model write SQL."},
  {"q": "A text-to-SQL executor opens SQLite read-only (mode=ro) and adds nothing else. Which model-written statement can still create a file on disk?",
   "options": ["DELETE FROM issues", "ATTACH DATABASE 'evil.db' AS evil", "SELECT COUNT(*) FROM issues"],
   "answer": 1, "why": "Read-only blocks writes to the open file, but ATTACH can still create a new one. Set the attach limit to 0, and reject anything that isn't a SELECT."},
  {"q": "The SELECT-only check passes a model's query that counts the rows of a 504-row table cross-joined with itself four times. What stops it from tying up the database?",
   "options": ["The 50-row limit", "Nothing: it's a valid read-only SELECT", "A time limit on the query"],
   "answer": 2, "why": "The query returns one row, so a row limit never fires. Only a time limit, enforced by the database, ends a slow query."}
]}
```

<details><summary>Go deeper: relationships and GraphRAG</summary>

Some questions are about links between records, not counts: "show every report of the same bug as #61". Vector
search retrieves chunks one by one; it never follows a `duplicate_of` link from one issue to the next.

```mermaid
flowchart LR
    A["#61"] -->|"duplicate_of"| B["#59"]
    C["#62"] -->|"duplicate_of"| B
    D["#240"] -->|"duplicate_of"| B
```

A recursive CTE (a query that keeps joining its own results until nothing new appears) follows the links in
plain SQL, and it passes the same executor. `UNION` drops rows already seen, so the walk ends even on a cycle.

```sql
WITH RECURSIVE cluster(id) AS (
  SELECT 61
  UNION
  SELECT i.id FROM issues AS i JOIN cluster AS c
    ON i.duplicate_of = c.id
    OR i.id = (SELECT duplicate_of FROM issues WHERE id = c.id)
)
SELECT id FROM cluster ORDER BY id
```

On `orbit.db` it returns 59, 61, 62 and 240.

A **knowledge graph** stores facts as (subject, relation, object) triples: a join table where the relation's
name is data. Graph databases such as Neo4j make following links the main operation.

**GraphRAG** usually means having a model read unstructured text, pull out the entities and relations into a
graph, then retrieve over that graph. It targets multi-hop questions (ones that chain several lookups) and
ones about the whole corpus. Building the graph costs model calls on every document, so it pays off when your
questions are mostly about relations and your data has no structure yet. When the links already live in
tables, as Orbit's do, try a recursive CTE first.

</details>

## Next

Phase 3's pieces still run as separate scripts; [Day 34: Capstone R2: Ask, a RAG Assistant with a UI](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md)
puts them together into one cited assistant that other people can try.
