# Chunking Strategies

Orbit's FAQ page answers 16 questions, so its one vector sits close to none of them. A question about the payload limit has to match a page that's mostly about other things, such as Windows, OIDC and SQS. And if search returns the whole 1,523-token leases page, the model reads all of it to answer one heartbeat question.

## The big picture

```mermaid
flowchart TD
    P["Leases page: 1,523 tokens, 9 sections"] -->|"cut at headings"| C["9 chunks of 31 to 370 tokens"]
    C -->|"label each one"| H["Header + chunk text"]
    H -->|"embed each"| V["9 focused vectors"]
    Q["Question about heartbeats"] -->|"search"| V
    V -->|"returns"| R["The Heartbeats chunk, not the page"]
```

A **chunk** is a slice of a document that you embed, store and retrieve as one unit. Retrieval returns chunks, not pages, so each one should cover one topic and make sense alone. **Chunk size** is a chunk's maximum length, counted in tokens. **Overlap** is text repeated between neighbouring chunks, so a fact that falls on a cut still lands whole in one of them.

> **Coming from Software Engineering?** Chunking is pagination for meaning. Overlap is a cursor that re-reads the last row, so a record that straddles two pages is complete on one of them.

## How it works

### 1. Cut twelve sentences by hand

Take twelve short sentences that retell the leases page. Sentence 4 says the default lease is 300 seconds, and sentence 5 says heartbeats renew it every 30 seconds. "How often is the 300-second lease renewed?" needs both. Cut them into cards of 4 sentences, moving forward by **size − overlap** each time:

| Overlap | Step | Cards | Sentences 4 and 5 together? |
|---|---|---|---|
| 0 | 4 | 1–4 · 5–8 · 9–12 | No: they're on different cards |
| 1 | 3 | 1–4 · 4–7 · 7–10 · 10–12 | Yes: card 2 |

One card of overlap saved the answer. If overlap equals size, the step is 0 and you never move forward.

### 2. Fixed size, in tokens, with overlap

A **fixed-size chunker** does the same with tokens: a window of 400 tokens, stepping 350 each time, for an overlap of 50.

```mermaid
flowchart LR
    A["Chunk 1: tokens 0 to 399"] -->|"step 350"| B["Chunk 2: tokens 350 to 749"]
    B -->|"step 350"| C["Chunk 3: tokens 700 to 1,099"]
    A -.-|"tokens 350 to 399 in both"| B
```

Count tokens, not characters: limits and prices are in tokens ([Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md)). In `cl100k_base`, the tokenizer OpenAI's embedding models count with, 400 tokens is about 1,530 characters of an English Orbit page but only about 630 of Hindi issue 63. The flaw is that a window cuts wherever the count runs out, mid-sentence or in the middle of a code example.

### 3. Split on structure

Orbit pages are Markdown ([Day 24](../../Phase_3_RAG/Day_024_document_ingestion/document_ingestion.md)), so the author already marked the topic boundaries. **Structure-aware chunking** cuts there:

```mermaid
flowchart TD
    L["Next line"] --> H{"Heading or blank line, outside a code fence?"}
    H -->|"no"| K["Add the line to the current block"]
    H -->|"yes"| P{"Same section, and the chunk still fits 400 tokens?"}
    P -->|"yes"| J["Add the block to the chunk"]
    P -->|"no"| N["Start a new chunk"]
```

Across all 45 Orbit pages, fixed 400/50 windows put 48 cuts inside code fences, the blocks of code between lines of three backticks. A heading-aware chunker puts 2.

> **Watch out:** a naive split on lines starting with `#` treats `# orbit.toml (3.x)`, a comment inside a code fence on the leases page, as a new section. Track whether you're inside a fence before you look for headings.

### 4. A contextual header on each chunk

A cut inside a section can strand its last piece, such as this tail of the leases page's sizing table:

```text
| CPU-heavy jobs using GIL-holding native code | 900–1800 | 60 |
| Flaky network to the broker | 600 | 30 |
```

Nothing in it says these are `lease_seconds` and `heartbeat_seconds`. A **contextual header** is a short label built from what you already know: site, page title, section. You prepend it to the text you embed:

```text
Orbit docs › Leases and heartbeats › Sizing the two settings
```

Keep the header out of the chunk's text. The header helps search match; the text is what [Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md) shows and quotes. These headers need no model call. [Day 31](../../Phase_3_RAG/Day_031_reranking_contextual_retrieval/reranking_contextual_retrieval.md) has a model write each chunk's context instead, at one call per chunk.

### 5. Compare chunkers with hit@k

Which chunker wins is a measurement, not an opinion. Score each one with **hit@k** from [Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md): did a right page appear in the top k? Chunks are mapped back to their pages first, so three chunks of one page don't fill the top 5. Here are 20 labelled queries, run through an offline word-overlap embedder:

| Strategy | Chunks | hit@1 | hit@5 |
|---|---|---|---|
| Whole pages | 45 | 0.70 | 0.95 |
| Heading-aware, 400 tokens | 423 | 0.60 | 0.95 |
| Heading-aware + header | 423 | 0.75 | 0.95 |

Each query is 0.05, so headers won back three queries that small sections lost. Small chunks are focused but lose the page's words, and the header returns them. A word-overlap embedder isn't a real one: rerun with real embeddings before you trust the ranking.

## When to use it

| Your text | Start with |
|---|---|
| Docs with headings: Markdown, or HTML converted on Day 24 | Split on headings, a few hundred tokens, header on |
| Flat prose: transcripts, emails | Fixed token windows, overlap about 10–15% |
| Short single-topic items: an issue title, one FAQ answer | Don't chunk: one item, one vector |

These are starting points. Changing the chunker means re-embedding everything, so measure before you commit.

## The code

```python
# script_id: day_025_chunking/chunk_one_doc
# run: runs · uv add tiktoken
import os
from dataclasses import dataclass
from pathlib import Path
import tiktoken

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
MAX_TOKENS = 400
enc = tiktoken.get_encoding("o200k_base")  # approximate, as on Day 4

@dataclass
class DocChunk:
    section: str
    text: str  # what you show and quote
    header: str  # embedded with the text, never shown

def count_tokens(text: str) -> int:
    return len(enc.encode(text))

def blocks(body: str) -> list[tuple[str, str]]:
    """Cut at headings and blank lines, but never inside a code fence."""
    out = []
    section = ""
    lines = []
    in_fence = False
    for line in body.splitlines() + [""]:
        if line.startswith("`" * 3):  # a Markdown code fence
            in_fence = not in_fence
        is_cut = not in_fence and (line.startswith("#") or not line.strip())
        if not is_cut:
            lines.append(line)
            continue
        if lines:
            out.append((section, "\n".join(lines)))
            lines = []
        if line.startswith("## "):
            section = line.removeprefix("## ")
    return out

def chunk(title: str, body: str) -> list[DocChunk]:
    chunks = []
    for section, block in blocks(body):
        if chunks and chunks[-1].section == section:
            joined = chunks[-1].text + "\n\n" + block
            if count_tokens(joined) <= MAX_TOKENS:
                chunks[-1].text = joined  # pack the section's blocks
                continue
        path = [p for p in ("Orbit docs", title, section) if p]
        chunks.append(DocChunk(section, block, " › ".join(path)))
    return chunks

page = (DATA_DIR / "docs" / "leases-and-heartbeats.md").read_text("utf-8")
_, front, body = page.split("---", 2)
meta = dict(line.split(": ", 1) for line in front.strip().splitlines())
chunks = chunk(meta["title"], body)
print(f"{count_tokens(body)} tokens -> {len(chunks)} chunks")
for c in chunks:
    print(f"{count_tokens(c.text):>5} tokens  {c.section or '(intro)'}")
print(f"\nFirst chunk, as embedded:\n{chunks[0].header}\n\n{chunks[0].text}")
```

```text
1523 tokens -> 9 chunks
   32 tokens  (intro)
  155 tokens  What a lease is
  346 tokens  Heartbeats
   86 tokens  Why duplicate execution is by design
  370 tokens  Sizing the two settings
   98 tokens  Heartbeat loss: ORB-1102
  129 tokens  Per-broker implementation
  215 tokens  Orbit 2.x
   31 tokens  See also

First chunk, as embedded:
Orbit docs › Leases and heartbeats

Leases let Orbit recover jobs from workers that crash, freeze or lose the network. They are
also the main reason a job can **run twice**.
```

Every cut lands on a heading, and each section fits in 400 tokens, so packing never had to split one. A single block over 400 tokens, such as a long table, stays whole; cap it with step 2's windows. The intro and "See also" are tiny; their headers carry most of their meaning.

## Quick check

```toy quiz
{"questions": [
  {"q": "A chunker with size 400 tokens and overlap 400 tokens loops forever. Why?",
   "options": ["The document is shorter than one chunk", "Each step moves forward by size − overlap, which is 0", "Overlap must be counted in characters"],
   "answer": 1, "why": "A window moves forward by size minus overlap. With equal values it never advances, so overlap must stay below the chunk size."},
  {"q": "A chunk holds only \"| Flaky network to the broker | 600 | 30 |\", and search never returns it for \"what lease should I use on a flaky network?\". What's the best fix?",
   "options": ["Prepend a header with the page title and section to the text you embed", "Make every chunk 2,000 tokens", "Lower hit@k from 5 to 1"],
   "answer": 0, "why": "The chunk lost the words that say what its numbers mean. A header such as \"Leases and heartbeats › Sizing the two settings\" puts them back for search, without changing the text you show."},
  {"q": "A Markdown chunker reports a section named \"orbit.toml (3.x)\", which is a comment inside a code example. What went wrong?",
   "options": ["The tokenizer split the heading", "The chunk size is too small", "It treated a line starting with # inside a code fence as a heading"],
   "answer": 2, "why": "Lines in a code fence can start with #. A chunker has to track whether it's inside a fence before it looks for headings."}
]}
```

<details><summary>Go deeper: semantic chunking</summary>

Headings mark topics only when the author wrote them. **Semantic chunking** finds topic changes from the text itself. Embed each sentence, compare each one with the next, and cut wherever the similarity drops sharply. A transcript that drifts from deploys to billing gets a cut where the talk changes, with no heading to guide it.

It has two costs. Indexing now needs one embedding per sentence, not per chunk, and the threshold is one more knob to tune. Chunk sizes also vary widely, so you still need a token cap.

On docs with headings, it rarely beats a heading-aware chunker with headers. Reach for it on flat text, and decide with the same hit@k table as step 5.

</details>

## Next

The chunks live in a Python list that's rebuilt on every run; [Day 26: Vector Search with pgvector](../../Phase_3_RAG/Day_026_pgvector_search/pgvector_search.md) stores them and their vectors in Postgres.
