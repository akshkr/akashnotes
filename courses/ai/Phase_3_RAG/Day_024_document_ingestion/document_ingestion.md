# Ingesting Documents: Parsing PDFs, HTML & More

Run Beautiful Soup's `get_text()` on Orbit's quickstart page and step 1 comes out as `Install Orbit¶`,
then `Copypython -m venv`: the copy button's label glued onto the command. The same text carries the
page's 45-link sidebar, its cookie banner and a newsletter pop-up. Search will rank all of it like real docs.

## The big picture

```mermaid
flowchart TD
    M[".md page"] -->|"front matter + body"| D["Document: clean Markdown + metadata"]
    H[".html page"] -->|"drop the junk, keep the blocks"| D
    P[".pdf file"] -->|"text, tables, page numbers"| D
    S["Scanned PDF"] -->|"OCR, or send the file"| D
    D -->|"Day 25 cuts it up"| C["Chunks to embed and search"]
```

Retrieval can only find what parsing kept. A **parser** turns one file format into text. Each one here
returns the same **Document**: the page as clean Markdown, with its headings, code and tables intact.
**Metadata** rides along: the page's id, the Orbit version it applies to and when it was updated. Later
days filter on it ([Day 27](../Day_027_hybrid_search/hybrid_search.md)) and cite it
([Day 28](../Day_028_rag_pipeline/rag_pipeline.md)).

> **Coming from Software Engineering?** Ingestion is the extract-and-transform half of an ETL job: one
> adapter per source format, all writing one schema. A bad parse throws no error; search gets
> quietly worse.

## How it works

### 1. Sort nine lines by hand

Here are nine lines from `quickstart.html`, shortened. Before any code, decide which to keep.

```html
<div class="announce">Orbit 2.x reaches end of life on 2026-12-31.</div>
<nav class="topnav"><a href="/en/stable/index.html">Docs</a> …</nav>
<h2 id="1-install-orbit">1. Install Orbit<a class="headerlink">¶</a></h2>
<pre><button class="copybtn">Copy</button><code class="language-bash">
orbit --version</code></pre>
<tr><th>Time</th><td>~10 minutes</td></tr>
<p>The worker must be able to import your job modules, …</p>
<div class="cookie-banner">We use cookies … <button>Accept all</button></div>
<footer>&copy; 2026 The Orbit maintainers.</footer>
```

| Lines | Verdict | Why |
|---|---|---|
| Banner, nav, cookie notice, footer | Drop | They repeat on every page and aren't its content |
| The `h2` | Keep as `## 1. Install Orbit`, without the `¶` | Day 25 splits pages at headings |
| The `pre` block | Keep every newline; drop the `Copy` button | The command must still run when pasted |
| The table row | Keep as a row: `Time`, `~10 minutes` | The value stays next to its label |
| The paragraph | Keep | It's the content |

Four of the nine lines are junk. The parser below makes this same sort, by rules.

### 2. Markdown first

Markdown is already the target format, so only the **front matter** needs parsing: a block of YAML
between two `---` lines at the top of each Orbit page.

```yaml
---
id: quickstart
title: Quickstart
section: Getting started
applies_to: 3.x
updated: 2026-10-21
---
```

Read it with a YAML parser, not `line.split(": ")`. Orbit's authors write `applies_to: "3.x"` on 20 pages
and `applies_to: 3.x` on 4. A hand-rolled split keeps the quotes, so a filter on `3.x` finds 4 of the 24
pages; YAML reads both as the same string. Store every value as a string, too: YAML turns `2026-10-21`
into a date object.

### 3. HTML without the junk

```mermaid
flowchart TD
    A["Whole HTML page"] -->|"1. read meta tags and the date"| B["Metadata"]
    A -->|"2. keep only article or main"| C["Main content"]
    C -->|"3. delete nav, buttons, ¶ links"| E["Content blocks"]
    E -->|"4. h2 to ##, pre to a code fence, tr to a row"| F["Clean Markdown"]
```

Order matters. The page's update date sits in a small strip that step 3 deletes, so read metadata first.
Delete by exact tag and class names: a loose pattern like `ad` also matches `heading` and `download`.

> **Watch out:** Collapse whitespace inside each block, never across the page. `" ".join(text.split())`
> on the whole page deletes every paragraph break and flattens code onto one line, and Day 25 splits on
> those breaks.

### 4. PDFs: text, tables, pages

A PDF stores glyphs (drawn characters) at positions on a page. It has no headings, paragraphs or
tables, only ink at coordinates, so a library rebuilds lines from the positions. Two libraries split the work:

| You need | How | What you get |
|---|---|---|
| Text, page by page | pypdf 7: `PdfReader(path).pages` and `page.extract_text()` | Lines rebuilt from positions; a table's grid is gone |
| Tables | pdfplumber: `page.extract_tables()` | Rows of cells, found from the drawn lines |
| Page numbers | Keep each page's number with its text | Day 28 can cite "release notes, p. 2" |

Import `pypdf`, never the old `PyPDF2` name. Single-column text comes out well; columns and tables are
where extraction guesses.

### 5. Scans: OCR or send the file

```mermaid
flowchart TD
    P["One PDF page"] --> T{"extract_text() returns real text?"}
    T -->|"yes"| K["Use it"]
    T -->|"no: empty"| S["A picture of text: a scan"]
    S -->|"local and cheap"| O["OCR, e.g. Tesseract"]
    S -->|"complex layout"| L["A model-based parser, e.g. Docling"]
    S -->|"nothing to install"| F["Send the file to the model (Day 14)"]
```

A scan stores pixels, not characters, so pypdf returns `""` and no text library can fix it. **OCR**
(optical character recognition) reads text out of the image. Sending the file
([Day 14](../../Phase_2_Building_with_LLM_APIs/Day_014_multimodal_inputs/multimodal_inputs.md)) gives the
model each page's text and an image, but you pay tokens on every call and the file leaves your machine.

## When to use it

| Your input | Parse with | Watch for |
|---|---|---|
| Markdown with front matter | PyYAML `safe_load`, then the body | Mixed quoting |
| HTML pages | Beautiful Soup and an exact junk list | Each site theme hides junk in new places |
| PDF with a text layer | pypdf for text, pdfplumber for tables | Columns and reading order |
| Scans, hard layouts | OCR or a model-based parser | Install size and speed |

One question about one file? Send the file and build no index. Many questions over many files: parse once
and index. [Day 32](../Day_032_long_context_vs_rag/long_context_vs_rag.md) puts numbers on that trade.

## The code

```python
# script_id: day_024_document_ingestion/load_document
# run: runs · uv add beautifulsoup4 pyyaml
import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
META = {"orbit:doc-id": "id", "orbit:applies-to": "applies_to"}
JUNK = ["script", "style", "nav", "header", "footer", "aside", "button"]
BLOCKS = ["h1", "h2", "h3", "p", "pre", "li", "tr"]

@dataclass
class Document:
    id: str
    text: str  # clean Markdown
    metadata: dict

def to_markdown(el) -> str:
    if el.name == "pre":  # code: keep every newline
        return "```\n" + el.get_text().strip() + "\n```"
    if el.name == "tr":  # one row per line keeps each value by its label
        cells = [c.get_text(" ", strip=True) for c in el.select("th, td")]
        return "| " + " | ".join(cells) + " |"
    text = " ".join(el.get_text().split())  # collapse inside one block only
    if el.name.startswith("h"):
        return "#" * int(el.name[1]) + " " + text
    return "- " + text if el.name == "li" else text

def load_document(path: Path) -> Document:
    raw = path.read_text(encoding="utf-8")
    if path.suffix == ".md":  # YAML front matter sits between two --- lines
        _, head, body = raw.split("---\n", 2)
        meta = {k: str(v) for k, v in yaml.safe_load(head).items()}
        return Document(meta.pop("id"), body.strip(), meta)
    soup = BeautifulSoup(raw, "html.parser")
    meta = {"updated": soup.find("time")["datetime"]}  # before junk goes
    for m in soup.find_all("meta", attrs={"name": list(META)}):
        meta[META[m["name"]]] = m["content"]
    root = soup.find("article") or soup.find("main") or soup.body
    for tag in root.find_all(JUNK) + root.select(".headerlink, .page-meta"):
        tag.decompose()  # menus, copy buttons, the ¶ after each heading
    for code in root.select(":not(pre) > code"):
        code.replace_with(f"`{code.get_text()}`")
    blocks = [to_markdown(el) for el in root.find_all(BLOCKS)]
    return Document(meta.pop("id"), "\n\n".join(blocks), meta)

def sections(doc: Document) -> dict[str, int]:
    """Prose words per heading. Drop code first: "# tasks.py" is no heading."""
    prose = re.sub(r"```.*?```", "", doc.text, flags=re.DOTALL)
    parts = re.split(r"^#+ (.*)$", prose, flags=re.MULTILINE)
    headings, bodies = parts[1::2], parts[2::2]
    return {h: len(b.split()) for h, b in zip(headings, bodies)}

md = load_document(DATA_DIR / "docs" / "quickstart.md")
html = load_document(DATA_DIR / "docs_html" / "quickstart.html")
print(md.metadata, html.metadata, sep="\n")
html_words = sections(html)
print(f"\n{'section':<24}{'.md':>5}{'.html':>7}")
for heading, n in sections(md).items():
    print(f"{heading:<24}{n:>5}{html_words.get(heading, 0):>7}")
```

```text
{'title': 'Quickstart', 'section': 'Getting started', 'applies_to': '3.x', 'updated': '2026-10-21'}
{'updated': '2026-10-21', 'applies_to': '3.x'}

section                   .md  .html
Quickstart                 50     94
1. Install Orbit            9      9
2. Start Redis             21     21
3. Write `orbit.toml`      41     41
4. Define a job            42     42
5. Check your setup        27     27
6. Start a worker          33     33
7. Enqueue jobs            77     77
8. Open the dashboard      47     47
9. Stop the worker         30     30
Next steps                 42     42
```

Every section of the HTML page has the same word count as its Markdown twin, and both agree on the version
and the date. The first section runs longer in HTML only because that page carries an "At a glance"
table the Markdown file doesn't have.

## Quick check

```toy quiz
{"questions": [
  {"q": "Your docs bot answers \"How do I install it?\" with a cookie notice and a list of nav links. What's the likely cause?",
   "options": ["The embedding model is too small", "The parser kept the page's boilerplate, so it was chunked and indexed like real content", "The question needs more retrieved chunks"],
   "answer": 1, "why": "get_text() on a whole HTML page keeps menus, banners and footers. Keep the main content and delete the junk before you chunk."},
  {"q": "pypdf's extract_text() returns an empty string for every page of a vendor's PDF, yet the pages look fine on screen. What's going on?",
   "options": ["The PDF is a scan: it holds pictures of text, not characters", "pypdf needs a newer version", "The text is there but in a different encoding"],
   "answer": 0, "why": "A scanned PDF has no text layer. Route it to OCR, a model-based parser, or send the file to a vision-capable model."},
  {"q": "After you clean every page with \" \".join(text.split()), the heading-based chunker returns one huge chunk per page. Why?",
   "options": ["The chunker's size limit is too high", "The cleanup deleted every line break, so the chunker can't find headings or paragraphs", "The pages had no headings to begin with"],
   "answer": 1, "why": "Collapsing whitespace across a whole page also removes the breaks that mark headings, paragraphs and code. Collapse inside each block only."}
]}
```

<details><summary>Go deeper: why PDF text comes out scrambled</summary>

Inside a PDF, a line of text is a drawing instruction like
`BT /F1 18 Tf 72 720 Td (Orbit Release Notes) Tj ET`: pick font F1 at 18 points, move to x=72, y=720,
draw this string. Nothing says "heading" or "table". An extractor sorts glyphs by position and guesses
where words and lines begin. The guess breaks in a few known places:

- **Columns:** two columns side by side can be read straight across, mixing their lines.
- **Reading order:** the file stores things in the order the authoring tool drew them, which may not be
  the order a person reads.
- **Spacing:** some tools place each glyph on its own, so words split or merge. pypdf's `space_width`
  argument tunes where it puts spaces.
- **Fonts with no Unicode map:** the page looks right but extracts as garbage. Treat it like a scan.

pypdf's `extract_text(extraction_mode="layout")` pads lines with spaces to keep columns in place. It
helps with columns and borderless tables but doesn't solve them; model-based parsers do better there.

</details>

## Next

Each Document is still a whole page, too much meaning for one vector; that's
[Day 25: Chunking Strategies](../Day_025_chunking/chunking.md).
