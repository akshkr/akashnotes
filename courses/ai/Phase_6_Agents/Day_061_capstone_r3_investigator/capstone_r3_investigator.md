# Capstone R3, Part 1: The Atlas Issue Investigator

Issue #22 reports one transcode job running on two workers at once. The answer was already on file: issue #4, the same lease problem six weeks earlier, and the `leases-and-heartbeats` docs page. A maintainer digs both out by hand. R3 finds them, cites them, and checks each citation in code before anyone reads the draft.

## The big picture

```mermaid
flowchart TD
    I["New issue #22"] --> L["load_issue: cut long bodies (Day 49), mark the body untrusted"]
    subgraph G["One thread per issue"]
        L --> R["recall: notes from past runs, off by default (Day 50)"]
        R --> A["agent: one model call per step, under budgets (Days 48, 53)"]
        A <-->|"tool calls"| T["tools: past issues, docs via MCP (Day 40), web (Day 38)"]
        A -->|"submit_diagnosis"| V["verify: every id and quote checked in code (Day 28)"]
        V -->|"a check failed: one repair"| A
        V --> D["diagnose: the cited Diagnosis"]
        D --> P["propose, approve, act (Days 55, 62)"]
    end
    G -.->|"state after every node"| CP[("SQLite checkpointer (Day 54)")]
```

R3 is Phase 6 assembled into one LangGraph graph ([Day 53](../Day_053_langgraph_graphs/langgraph_graphs.md)); each box names the day that built it. An **investigator** is an agent that gathers evidence on one issue. Its verdict is a **diagnosis**: a summary, the probable cause, next steps, doc citations with exact quotes, similar past issues and a `needs_human` flag. Each issue runs on its own **thread**, [Day 54](../Day_054_langgraph_durability/langgraph_durability.md)'s line of checkpoints: the checkpointer saves the state after every node, so the thread is a case file you can reopen.

The model has no write tools. It can only lead to a proposed comment, and in Part 1 the approval node rejects every proposal; [Day 62](../Day_062_capstone_r3_ship/capstone_r3_ship.md) swaps in [Day 55](../Day_055_human_in_the_loop/human_in_the_loop.md)'s reviewer.

> **Coming from Software Engineering?** The graph is a workflow engine with its run log in SQLite: `thread_id` is the job id, and a checkpoint is a savepoint you resume from. `verify` is a contract test that runs on every output.

## What this release adds

### One case file, by hand

Here is issue #22 (Orbit 2.8.0) traced through the graph, with [Day 50](../Day_050_agent_memory/agent_memory.md)'s memory off, as R3 ships. The search results are Atlas's real keyword search; the model's choices are illustrative.

```mermaid
sequenceDiagram
    participant G as Graph
    participant M as Model
    participant T as Tools
    participant S as MCP
    G->>M: issue 22, body marked untrusted
    M->>T: search_issues
    Note right of M: same job two workers lease
    T-->>M: 4 first, then 16, 22 itself, 176, 187
    M->>S: search_docs
    Note right of M: lease expired heartbeat
    S-->>M: leases-and-heartbeats first
    M->>T: get_doc_section
    T-->>M: the page text
    M->>G: submit_diagnosis: the page, issue 4
```

That's four model calls and three tool calls. The issue search returns #22 itself, because the database holds the new issue too. The draft names the cause: the in-process transcoder blocks heartbeats, so the 300-second lease runs out and a second worker claims the job.

### Code checks every citation

`verify` runs before the draft goes anywhere. It needs no model, so it's free and exact:

| Check | In #22's draft | Result |
|---|---|---|
| `leases-and-heartbeats` is a real doc id | yes | pass |
| The quote "If the deadline passes without an acknowledgement, the broker assumes the worker is gone" is on that page | yes | pass |
| Issue #4 exists, and the list leaves out #22 itself | yes | pass |
| ~~A paraphrase, "the lease expires when heartbeats stop"~~ | not on the page | fails: back for a repair |

The quote check ignores Markdown marks and line breaks, so `**claimable again**` still matches a plain quote. A failed check goes back to the model as a tool error that says what to fix. After one repair turn (`max_repairs=1`), the run ends `unverified`, with `needs_human=true`.

### Docs through Atlas's own MCP server

```mermaid
flowchart TD
    C["search_docs call"] --> S["Start Day 40's server over stdio"]
    S -->|"it answers"| H["Hits from keyword_search, about 0.3 s slower"]
    S -->|"it refuses the query"| E["The server's error goes to the model"]
    S -->|"won't start, crashes or hangs 15 s"| F["The same keyword_search, in-process"]
```

The server (`python -m atlas.mcp_server`) is [Day 40](../../Phase_4_Tools_and_MCP/Day_040_mcp_servers/mcp_servers.md)'s: read-only, with one tool. Both paths run the same search over the 45 docs pages, so a fallback changes the speed, never the answer. A refusal ("no keywords of 3 or more letters") isn't a crash: the model needs that message to fix its query, so it isn't hidden. Web search ([Day 38](../../Phase_4_Tools_and_MCP/Day_038_built_in_tools/built_in_tools.md)) is off unless you set `ATLAS_WEB=1`, because it's paid per call.

### Every limit is an exit

| Limit (`AgentConfig`) | Default |
|---|---|
| `max_steps` | 8 model calls |
| `max_seconds` | 120 s spent inside nodes |
| `max_tokens` | 60,000, input and output together |
| `max_errors` | 3 failing tool steps in a row |

Any of [Day 48](../Day_048_first_agent/first_agent.md)'s limits sends the run to `diagnose`, which returns a partial diagnosis with `needs_human=true` and the `stop_reason`. Nothing raises, so a maintainer always gets a case file.

### A thread per issue

`investigate(22)` uses the thread `issue-22`, and what it does depends on what that thread holds:

| The thread is… | `investigate(22)`… |
|---|---|
| new | runs from `load_issue` |
| part-way (a crash, or a pause) | continues from the last checkpoint |
| finished | returns the saved diagnosis: no model call, $0 |

> **Watch out:** A finished thread returns as saved. After you change the prompt, `python -m atlas.investigate 22` still prints the old diagnosis; pass a new thread id (`python -m atlas.investigate 22 issue-22-v2`) to run it again.

## The code

This is `build_investigator_graph()` from `atlas/graph.py`, one of the starter's three empty functions, solved. The nodes (`load_issue`, `agent`, `verify` and the rest) are functions in the same file. `limit_hit()` returns the first budget the state has reached, or `None`, and `SUBMIT` is `"submit_diagnosis"`.

```python
# script_id: day_061_capstone_r3_investigator/build_graph
# fragment: atlas/graph.py in the R3 folder; its tests run it
def build_investigator_graph(*, checkpointer=None,
                             config: AgentConfig = AgentConfig(),
                             approval_node: Callable | None = None,
                             tracker=None, llm=None,
                             memory: MemoryStore | None = None):
    """The investigator as one graph. Its hooks (llm, tracker, approval_node)
    let the tests and Day 62 swap parts without editing this file. Building
    it makes no model call."""
    llm = llm or make_chat_model()
    if config.use_memory and memory is None:
        memory = MemoryStore(STATE_DIR / "memory.sqlite")
    deps = Deps(llm=llm.bind_tools([*model_tools(), submit_tool()]),
                config=config, tracker=tracker or MockTracker(),
                memory=memory)

    def after_agent(s: AgentState) -> str:
        calls = s["messages"][-1].tool_calls
        if not calls or any(c["name"] == SUBMIT for c in calls):
            return "verify"  # plain text instead of submit gets a repair too
        return "diagnose" if limit_hit(s, config) else "tools"

    def after_tools(s: AgentState) -> str:
        return "diagnose" if limit_hit(s, config) else "agent"

    def after_verify(s: AgentState) -> str:
        done = (s.get("draft") or s["repairs"] > config.max_repairs
                or limit_hit(s, config))
        return "diagnose" if done else "agent"

    g = StateGraph(AgentState)
    nodes = {"load_issue": load_issue, "recall": recall, "agent": agent,
             "tools": tools, "verify": verify, "diagnose": diagnose,
             "propose_actions": propose_actions, "act": act}
    for name, fn in nodes.items():
        g.add_node(name, lambda s, fn=fn: fn(s, deps))
    g.add_node("approval", approval_node or dry_run_approval)
    g.add_edge(START, "load_issue")
    g.add_edge("load_issue", "recall")
    g.add_edge("recall", "agent")
    g.add_conditional_edges("agent", after_agent,
                            ["tools", "verify", "diagnose"])
    g.add_conditional_edges("tools", after_tools, ["agent", "diagnose"])
    g.add_conditional_edges("verify", after_verify, ["agent", "diagnose"])
    g.add_edge("diagnose", "propose_actions")
    g.add_edge("propose_actions", "approval")
    g.add_edge("approval", "act")
    g.add_edge("act", END)
    return g.compile(checkpointer=checkpointer)
```

`approval_node or dry_run_approval` is the seam Day 62 uses, and the checkpointer goes in at `compile()`: that's what makes `issue-22` a thread you can resume.

The whole project is in [the R3 folder](../../releases/r3/). In its `starter/`, fill in `build_investigator_graph()` from this page first, since most tests run the graph. The starter also leaves `make_approval_node()` and `gate()` to write, which Day 62 covers. Run `uv run pytest -q` there until all 16 tests pass; they use a scripted model (a fake that follows a script), so they need no key and cost $0.

## The numbers

| Number | Value | How it's measured |
|---|---|---|
| Smoke-set success: must-cite · duplicate found · `needs_human` agrees | pending | `atlas.investigate --smoke` on the 5 gold issues (#13, #20, #22, #189, #227). Every gold `must_cite_docs` page is among the verified citations; every gold `should_find_issues` id is in `similar_issue_ids`; `needs_human` equals the gold label. Stop reasons are counted alongside |
| Steps per issue (mean) | pending | model calls per run, smoke set |
| $ per issue | pending | token cost at `config.PRICES` plus web-search fees, averaged per issue (prices as of 2026-11, verify) |

`uv run python -m atlas.investigate --smoke` writes these rows to `runs/r3_smoke.json`. The values stay pending until the course records its runs. Without a key the scripted model runs and still reports a small cost: never publish a keyless run's numbers. Two known failures to expect: a keyless run misses every must-cite doc, because the scripted model cites whatever ranks first. And #227's log of about 32,000 tokens loses its middle: Atlas keeps only the first and last 750 tokens, where [Day 49](../Day_049_context_engineering/context_engineering.md) fetched the rest by reference.

Cost: about $0.10 on gpt-6-luna for the smoke set, and about $0.50 for the day with reruns (illustrative; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "An agent's diagnosis quotes a docs page, but the sentence it quotes isn't on that page. What should catch this before a maintainer sees it?",
   "options": ["A line in the system prompt asking for exact quotes", "Code that checks the quote is on the cited page", "A second model that grades the diagnosis"],
   "answer": 1, "why": "A prompt asks; it doesn't check. A substring check against the page is free and exact, and it needs no model call."},
  {"q": "You change an agent's prompt and rerun it on the same issue. It prints the old answer instantly, for $0. What's the most likely cause?",
   "options": ["The model cached its reply", "The run reused a finished thread, so the checkpointer returned the saved result", "The new prompt failed to load"],
   "answer": 1, "why": "The run code found the thread already finished and returned its saved state, so nothing ran. Use a new thread id to run the changed agent."},
  {"q": "An agent reaches its 8-call limit before it has a verified answer. What should it return?",
   "options": ["An exception, so the caller retries", "A partial result marked for a person, with the reason it stopped", "Its best unverified draft, as if it were done"],
   "answer": 1, "why": "A limit is an exit, not a crash. A partial result that says why it stopped gives a person something to act on."}
]}
```

## Next

R3 writes a cited diagnosis, but a crash mid-write could post a comment twice, nobody approves its writes yet, and no CI gate checks its runs; [Day 62: Capstone R3, Part 2: Durable, Evaluated, Shippable](../Day_062_capstone_r3_ship/capstone_r3_ship.md) makes it shippable.
