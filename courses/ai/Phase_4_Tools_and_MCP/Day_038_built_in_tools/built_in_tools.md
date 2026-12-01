# Built-in Tools: Web Search & Code Interpreter

Issue #88's warning comes from Python, and no Orbit file says when Python will act on it. A maintainer on
Orbit 2.9 sees `datetime.utcnow()` deprecation warnings, and Orbit's tracker says the 3.0 line fixed them,
but not whether Python has removed `utcnow()` yet. That fact lives on docs.python.org, and the provider
can search it for you at $10 per 1,000 searches, plus the tokens the results add.

## The big picture

```mermaid
sequenceDiagram
    participant App as Your app
    participant API as OpenAI
    participant Web as The web
    Note over App,API: Your own tool (Day 35)
    API-->>App: function_call search_issues
    App->>API: function_call_output
    Note over App,Web: A hosted tool
    App->>API: request with web_search
    API->>Web: search, read pages
    API-->>App: web_search_call record + answer with citations
```

A **hosted tool** (also called built-in) runs on the provider's servers, inside your request, as `file_search`
did on [Day 32](../../Phase_3_RAG/Day_032_long_context_vs_rag/long_context_vs_rag.md). Unlike your own tools
from [Day 35](../Day_035_function_calling/function_calling.md), your code never runs it and never answers it. The response holds a **`web_search_call`** item, a record of what was
searched, and a **`url_citation`**: a note tying a span of the answer to the page that supports it.

> **Coming from Software Engineering?** Your own tool is a library in your process; a hosted tool is a
> managed service. You run no servers, pay per call and get fewer knobs.

## How to decide

### 1. Read one response by hand

Here is a trimmed web-search response for the Python half of the question:

```json
[{"type": "web_search_call", "status": "completed",
  "action": {"type": "search", "query": "python utcnow removal version",
    "sources": [{"type": "url", "url": "https://docs.python.org/…"}]}},
 {"type": "message", "content": [{"type": "output_text",
  "text": "utcnow() is deprecated since 3.12 ([docs.python.org](…)).",
  "annotations": [{"type": "url_citation",
    "start_index": 34, "end_index": 56,
    "url": "https://docs.python.org/…", "title": "datetime"}]}]}]
```

The offsets are character positions in `text`: `text[34:56]` is the inline link, right after the claim it
backs. `sources` lists every page the search read, often more than it cites, and arrives only when you ask
for it with `include=["web_search_call.action.sources"]`. OpenAI's docs require any UI that shows these
answers to render the citations as clickable links.

> **Watch out:** Searching is optional under `tool_choice="auto"`. If the model thinks it knows the answer,
> it replies from memory with no citations. Treat citations as a list that may be empty, and set
> `tool_choice="required"` when an answer must cite the web.

### 2. Hosted or your own tool

```mermaid
flowchart TD
    Q{"Is the answer in your own data?"} -->|"yes"| O["Your own tool over it, like search_issues"]
    Q -->|"no: it's on the web"| L{"May the query leave your servers?"}
    L -->|"no"| D["Your own crawl and index"]
    L -->|"yes"| V{"Thousands of searches a day?"}
    V -->|"no"| H["Hosted web_search: one line in tools"]
    V -->|"yes"| P["Price it against a search API"]
```

Once the answer is on the web, the choice is whose web search to use:

| | Hosted (`web_search`) | A web search you build |
|---|---|---|
| What you build | One line in `tools` | A search API client or your own crawl and index, page fetching, citation code |
| Who runs it | The provider, inside the request | Your code, as a function tool between requests |
| Cost | $10 per 1,000 searches, plus result tokens | The API plan or crawl servers, plus tokens and your time |
| Control | A domain allowlist and how much result text to read | Sources, ranking, caching: anything you write |
| Data | The query goes to the provider | A search API sees the query too; only your own crawl keeps it in |

Apply it to the maintainer's question. "Did Orbit fix it?" lives in Orbit's tracker, so the first node
sends it to Atlas's own `search_issues`, which finds issue #88 for free. "Has Python removed `utcnow()`
yet, and in which version?" isn't in any Orbit file: #88 says only "scheduled for removal in a future
version". The query holds nothing private, and Atlas asks it a few times a day. That half goes to
`web_search`, limited to `docs.python.org` so no blog post can answer for Python.

### 3. Mix hosted tools with yours

One request can carry both kinds, with one rule for your loop: **answer only `function_call` items.** A
`web_search_call` is already finished, so it goes back into the history as a record, never with a
`function_call_output`.

```json
{"tools": [
   {"type": "web_search", "search_context_size": "low",
    "filters": {"allowed_domains": ["docs.python.org"]}},
   {"type": "function", "name": "search_issues",
    "parameters": "…the schema from Day 35"}],
 "max_tool_calls": 3}
```

`search_context_size` sets how much result text the model reads (`low`, `medium` by default, or `high`),
and `max_tool_calls` caps the built-in calls in one response, across all hosted tools. Web pages are
untrusted input that can carry instructions, so keep web search away from tools that change things
([Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md)).

### 4. The code interpreter

The **code interpreter** runs Python the model writes in a sandbox container on the provider's side. The
`container` field is required: `{"type": "auto", "memory_limit": "1g"}` lets the API create one. Take a
question about Orbit's bugs:

| "Which component's bugs rose most in 2026?" | Code interpreter | Local Python |
|---|---|---|
| What you do | Upload a CSV, ask the question | Write about a dozen lines |
| Cost | $0.03 per 20-minute session (1 GB) + tokens | $0 |
| Data | The CSV leaves your servers | Stays with you |
| Answer | `core`: 5 bugs in Jan–Jun, 12 in Jul–Dec | The same counts, every run |

Pay for the sandbox when the question changes each time and the data may leave. A nightly report that runs
the same sum belongs in plain code. Containers expire after 20 idle minutes, so download any files the
model makes before then. Running untrusted code safely on your own machines is
[Day 72](../../Phase_8_Safety_and_Security/Day_072_sandboxing_computer_use/sandboxing_computer_use.md).

Prices are as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing).

## The code

```python
# script_id: day_038_built_in_tools/web_search_answer
# run: needs key · uv add "openai>=3.46,<4"
import os
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
# USD, as of 2026-11 (verify on the pricing page)
PRICE_IN = 0.10 / 1_000_000   # gpt-6-luna, per input token
PRICE_OUT = 0.50 / 1_000_000  # per output token
SEARCH_FEE = 10 / 1_000       # $10 per 1,000 web searches
QUESTION = ("Orbit 2.9 on Python 3.12 warns that datetime.utcnow() is "
            "deprecated and scheduled for removal. Has Python removed "
            "utcnow() yet, and if so, in which version?")

client = OpenAI()
resp = client.responses.create(
    model=MODEL,
    tools=[{"type": "web_search",
            "search_context_size": "low",  # less result text, fewer tokens
            "filters": {"allowed_domains": ["docs.python.org"]}}],
    tool_choice="required",  # this answer must cite the web
    max_tool_calls=3,        # caps the searches, and so the fee
    include=["web_search_call.action.sources"],
    input=QUESTION,
)
print(resp.output_text, "\n")

citations = []
for item in resp.output:
    if item.type == "message":
        for part in item.content:
            if part.type == "output_text":
                for note in part.annotations:
                    if note.type == "url_citation":
                        citations.append(note)
for n, c in enumerate(citations, 1):
    print(f"[{n}] {c.title}: {c.url}")

calls = [i for i in resp.output if i.type == "web_search_call"]
read = sum(len(getattr(c.action, "sources", None) or []) for c in calls)
print(f"web calls: {len(calls)} · pages read: {read}")
usage = resp.usage
cost = (usage.input_tokens * PRICE_IN + usage.output_tokens * PRICE_OUT
        + len(calls) * SEARCH_FEE)
print(f"cost: ${cost:.4f} ({usage.input_tokens:,} tokens in, "
      f"{usage.output_tokens:,} out, {len(calls)} web calls)")
```

```text
Output pending: filled from a recorded run.
```

Look for the answer, a numbered list of docs.python.org pages, and a cost line where the fee outweighs the
tokens: about 3,000 tokens in costs $0.0003, one search $0.01 (illustrative). The code charges the fee for
every `web_search_call`, so its cost is an upper bound. Some calls may open a page rather than search, and
those may not bill (⚠ verify against current docs).

Cost: about $0.01–$0.03 on gpt-6-luna, one to three searches plus a few thousand tokens (prices as of
2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A maintainer asks an assistant whether their project's own 3.0 release fixed a bug they reported. The assistant uses hosted web search and cites a stranger's blog post. What should it have used?",
   "options": ["Web search limited to the project's domain", "Its own issue-search tool over the project's tracker", "The code interpreter, to test the bug"],
   "answer": 1, "why": "The answer lives in the project's own data. Your own tool reaches it for the cost of tokens, with no fee and no stranger in between."},
  {"q": "A tool loop offers the model hosted web_search and its own search_issues function. Which items in a response should the loop send a function_call_output for?",
   "options": ["Every tool item, including web_search_call", "Only the web_search_call items", "Only the function_call items"],
   "answer": 2, "why": "Hosted calls are finished inside the request. They go back into the history as records; only your own tools wait for an answer."},
  {"q": "A nightly report asks the code interpreter the same question every night: how many bugs each component got this month. What's the better design?",
   "options": ["A few lines of local Python over the same data", "A bigger container for faster runs", "Web search for the counts"],
   "answer": 0, "why": "A fixed sum needs no model. Local code costs nothing, keeps the data in-house and gives the same answer every run."}
]}
```

## Next

Hosted tools come from one provider and your own tools live in your loop alone;
[Day 39: MCP: Connecting to Tool Servers](../Day_039_mcp_clients/mcp_clients.md) plugs in tool servers that
any app can use.
