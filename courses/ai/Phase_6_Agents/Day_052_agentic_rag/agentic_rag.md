# Agentic RAG: Search as a Tool

Some questions need a word that only shows up after you read the first search result. A maintainer asks Atlas: *a flow step that returns a big query result fails after finishing its work; will its retries fix it?* The page that answers talks about ORB-1202, a code the question never mentions, so a search with the question's words misses it.

## The big picture

```mermaid
flowchart TD
    Q["Question"] --> M["Model reads what it has"]
    M -->|"wants a fact"| G{"Your code: searches left, anything new?"}
    G -->|yes| S["search_docs(query)"]
    S -->|"2 best chunks"| M
    G -->|"no: answer now"| A["Answer, citing doc_ids"]
    M -->|"has enough"| A
```

Classic RAG ([Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md)) searches once with the question's words, then answers. **Agentic RAG** gives the search to the model as a tool, so it can read the results and search again with a better query. Each search is a **hop**. A **multi-hop question** needs more than one, because a later query depends on an earlier result. Your code still owns the stop rules, as in [Day 48](../Day_048_first_agent/first_agent.md).

> **Coming from Software Engineering?** Classic RAG is one SQL query, then render whatever came back. Agentic RAG is a debugging session, where each `grep` result tells you what to grep for next.

## How it works

### 1. A two-hop question by hand

Six Orbit chunks, a keyword search that returns the best 2, and the question above:

| Search | Query | Top 2 | What it learns |
|---|---|---|---|
| Hop 1 | the question's own words | `api-reference-flow`, `flows-steps-and-state` | "fails with PayloadTooLarge (ORB-1202) after doing its work"; nothing on retries |
| Hop 2 | "ORB-1202 retried" | `flows-error-handling`, `api-reference-flow` | "the same code returns the same value, so expect them to end in the DLQ" |

Classic RAG stops after hop 1. The page that answers shares one word with the question ("returns"), so it never makes that top 2. Hop 2's query is built from a code hop 1 found. The answer: no, every retry fails the same way; write the result to object storage and return its key.

### 2. Search as a tool

The search becomes one more function tool for the [Day 35 tool loop](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md). The model sees only this:

```json
{"type": "function", "name": "search_docs", "strict": true,
 "description": "Keyword search over the Orbit docs.",
 "parameters": {"type": "object", "required": ["query"],
                "properties": {"query": {"type": "string"}},
                "additionalProperties": false}}
```

Behind it can sit any retriever: [Day 27's hybrid search](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md) plus [Day 31's reranker](../../Phase_3_RAG/Day_031_reranking_contextual_retrieval/reranking_contextual_retrieval.md). The instructions add one planning rule: search for one fact at a time, and build the next query from words in the last results.

> **Watch out:** Force a search on the first call (`tool_choice="required"`). Otherwise the model may answer a familiar-sounding question from memory, with no search and nothing to cite.

### 3. When to stop searching

```mermaid
stateDiagram-v2
    state "Searching" as S
    state "Answer: the model has enough" as A
    state "Forced answer: 4 searches used" as B
    state "Forced answer: nothing new found" as N
    [*] --> S
    S --> S: a new chunk came back
    S --> A: the model answers
    S --> B: the budget is spent
    S --> N: a search returned only seen chunks
```

A model that can't find the answer tends to rephrase the same query until the budget runs out. So your code stops it: after 4 searches, or after a search that brings back only chunks it has seen. Either way it makes one last call with `tool_choice="none"`, so the run ends with an answer from the evidence, not a blank.

### 4. The deep-research pattern

```mermaid
flowchart TD
    Q["Big question"] --> P["Split into sub-questions"]
    P -->|"independent: in parallel"| B["Several searches in one turn"]
    B --> R["Read the results"]
    R -->|"a lead to follow"| D["One search, then the next"]
    D --> R
    R -->|"enough"| W["Report, citing every source"]
```

Long research tasks scale the same loop. Independent sub-questions go out together as parallel calls (breadth); a sub-question that needs an earlier answer waits (depth). To mix in public pages, add the hosted `web_search` tool from [Day 38](../../Phase_4_Tools_and_MCP/Day_038_built_in_tools/built_in_tools.md) beside `search_docs`. Splitting the work across agents is [Day 64](../../Phase_7_Multi_Agent_Systems/Day_064_multi_agent_when/multi_agent_when.md)'s topic.

## When to use it

| The question | Use | Why |
|---|---|---|
| One fact, an exact name or error code | Classic | One search finds it; the agent only adds calls |
| Multi-hop: the next query needs an earlier answer | Agentic | Later queries use words from earlier results |
| Vague, in words the docs don't use | Agentic | The model fixes its query after seeing results |
| A tight latency budget, or very high volume | Classic, plus a reranker | Each hop is another model call |

On Orbit's multi-hop eval questions, expect the agent to find about 0.95 of the right pages against classic's 0.78. It costs about 3 times as much and takes twice as long (all illustrative). A good default: run classic first, and hand the question to the agent only when classic can't answer it.

## The code

```python
# script_id: day_052_agentic_rag/search_tool_loop
# run: needs key · uv add "openai>=3.46,<4"
import json, os, re
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
MAX_SEARCHES = 4
CHUNKS = {  # stand-in: 6 Orbit chunks typed in; Day 27 builds real search
    "api-reference-flow": "A step whose result is larger fails with "
    "PayloadTooLarge (ORB-1202) after doing its work. That is painful for "
    "expensive steps, so write big outputs to object storage and return a key.",
    "flows-error-handling": "ORB-1202 and ORB-1201 are retried like other "
    "failures, but the same code returns the same value, so expect them "
    "to end in the DLQ.",
    "faq": "512 KB by default, set by [limits] max_payload_kb.",
    "retries-and-backoff": "Orbit retries every exception.",
    "scheduling-delays": "When an attempt fails, Orbit puts the job back "
    "on the queue with a delay chosen by the retry policy.",
    "flows-steps-and-state": "Returning a datetime, a set or an ORM object "
    "fails the step with ORB-1201 SerializationError."}
SEARCH_DOCS = {"type": "function", "name": "search_docs", "strict": True,
               "description": "Keyword search over the Orbit docs.",
               "parameters": {"type": "object", "required": ["query"],
                              "properties": {"query": {"type": "string"}},
                              "additionalProperties": False}}
RULES = ("Answer only from search results, citing doc_ids. Search for one "
         "fact at a time; build each query from words in the last results.")

def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_-]+", text.lower()))
def search_docs(query: str) -> dict[str, str]:
    def overlap(doc_id: str) -> int:  # query words the chunk also has
        return len(words(query) & words(CHUNKS[doc_id]))
    best = sorted(CHUNKS, key=overlap, reverse=True)[:2]
    return {doc_id: CHUNKS[doc_id] for doc_id in best}

def agentic_ask(question: str) -> str:
    client = OpenAI()
    items = [{"role": "user", "content": question}]
    seen = set()  # doc_ids the model has already read
    choice = "required"  # search before answering
    for search in range(1, MAX_SEARCHES + 2):  # 4 searches, then an answer
        resp = client.responses.create(
            model=MODEL, instructions=RULES, input=items, tools=[SEARCH_DOCS],
            tool_choice=choice, parallel_tool_calls=False)  # 0 or 1 call
        items += resp.output
        calls = [item for item in resp.output if item.type == "function_call"]
        if not calls:
            return resp.output_text
        query = json.loads(calls[0].arguments)["query"]
        hits = search_docs(query)
        new = set(hits) - seen
        seen |= new
        print(f"search {search}: {query!r} -> new: {sorted(new)}")
        items.append({"type": "function_call_output",
                      "call_id": calls[0].call_id, "output": json.dumps(hits)})
        choice = "none" if search == MAX_SEARCHES or not new else "auto"

print(agentic_ask("A flow step that returns a big query result fails after "
                  "finishing its work. Will its retries fix it?"))
```

```text
Output pending: filled from a recorded run.
```

Look for two `search` lines, the second naming ORB-1202, then an answer that cites `flows-error-handling`: the retries fail the same way, so return a key to stored data. Your queries' wording will differ.

Cost: under $0.01 on gpt-6-luna (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A RAG app searches once with the user's words and answers wrongly, though the right page is in the index and uses a term from the first result. What helps most?",
   "options": ["A bigger model for the answer", "Search as a tool, so the model can search again with the new term", "Longer chunks"],
   "answer": 1, "why": "The answer page shares few words with the question; only a second search, built from the first result, can reach it."},
  {"q": "A support bot gets thousands of questions an hour, each asking what one Orbit error code means. Classic or agentic RAG?",
   "options": ["Agentic: it is always more accurate", "Agentic, with a higher search budget", "Classic: one search finds an exact code, and each extra hop is another model call"],
   "answer": 2, "why": "Single-fact lookups don't need hops; the agent only adds cost and latency."},
  {"q": "An agentic RAG run rephrases the same docs search 4 times, then stops with an empty answer. What fix ends the run with an answer?",
   "options": ["Stop when a search finds nothing new, and make one last call with tools turned off", "Raise the search budget to 20", "Turn on parallel tool calls"],
   "answer": 0, "why": "A repeat that brings back only seen chunks won't help; a final call with tool_choice none must answer from the evidence."}
]}
```

## Next

The control flow still lives in one hand-written `for` loop; [Day 53: LangGraph I: Graphs, State & Routing](../Day_053_langgraph_graphs/langgraph_graphs.md) turns it into an explicit graph.
