# LangGraph II: Durable Execution, Checkpoints & Time Travel

A redeploy mid-run wipes everything the Atlas investigator knew about issue #96. The restart pays
for every model call again, and the comment it had already posted goes up a second time.

## The big picture

```mermaid
flowchart TD
    S1["Step 1: search past issues"] -->|"save"| C1["Checkpoint 1"]
    C1 --> S2["Step 2: post a comment"]
    S2 -->|"crash: no save"| X["Process dies"]
    X -->|"new process, same thread_id"| C1
    S2 -->|"save"| C2["Checkpoint 2"]
    C2 --> D["Done"]
```

A **checkpoint** is a saved copy of the graph's state after one step. The **checkpointer** is where
checkpoints live (a SQLite file here), and the **thread_id** names one run's line of checkpoints. A
crashed run reloads its last checkpoint and goes on from there, so only the step that died runs again.

> **Coming from Software Engineering?** It's a job queue's at-least-once delivery: the handler that
> was running when the worker died runs again. So, like a webhook receiver, the handler must be safe to
> run twice.

## How it works

### 1. A crash on paper

Trace one run on issue #96, built on the
[Day 53](../Day_053_langgraph_graphs/langgraph_graphs.md) graph. The process dies inside step 2, after
the comment is posted but before checkpoint 2 is written.

| Step | Node does | Effect in the world | Checkpoint |
|---|---|---|---|
| 1 | search past issues | none | 1 saved |
| 2 | post a comment | **comment 1 posted** | 2 lost (crash) |
| resume | load checkpoint 1, run step 2 again | **comment 2 posted** | 2 saved |

Step 1 doesn't rerun, which saves its tokens. Step 2 does, and that's the price: a step may run twice,
so its side effects may happen twice.

### 2. Save every step under a thread

You pass a checkpointer to `compile(checkpointer=...)` and a thread on every call:

```json
{"configurable": {"thread_id": "issue-96"}, "recursion_limit": 10}
```

LangGraph writes a checkpoint after each step under that `thread_id`. With `durability="sync"`, each
write lands before the next step starts, so a crash loses at most the step that was running. The
default, `"async"`, writes while the next step runs: faster, but a crash can cut off the last save.
Picking a checkpointer: `InMemorySaver` for tests, `SqliteSaver` for one machine, `PostgresSaver` for
many workers.

### 3. Resume with the same thread_id

```mermaid
sequenceDiagram
    participant P as New process
    participant DB as SQLite checkpoints
    participant G as Graph
    P->>DB: get_state(issue-96)
    DB-->>P: steps = [search], next = comment
    P->>G: invoke(None, same config)
    G->>G: run step 2 from its first line
```

`invoke(None, cfg)` means "continue this thread". `get_state(cfg).next` names the step that will run.

> **Watch out:** Resuming with the original input instead of `None` starts the thread over from the
> top, on top of the saved state. In the code below, `steps` would hold `search` twice.

### 4. Make every side effect safe to run twice

An effect is **idempotent** when doing it twice leaves the world as doing it once. Reading a doc is;
posting a comment isn't, so it gets an **idempotency key**: a name for this one effect that comes out
the same on every rerun. Build it from the `thread_id`, the action and its arguments. The `thread_id`
scopes it: a resume reuses the thread and finds the key, while a new thread posts its own comment.
An **effects ledger**, a table that survives the crash as the checkpoints do, records each key once
its effect is done.

```mermaid
flowchart TD
    K["key = issue-96 / post_comment / its text"] --> Q{"Key in the effects ledger?"}
    Q -->|"yes"| S["Skip: it already happened"]
    Q -->|"no"| P["Post the comment"]
    P --> R["Record the key"]
```

One gap is left: a crash between posting and recording the key still posts twice. The full fix is an API that accepts the key with the
request and refuses a repeat, as payment APIs do with an `Idempotency-Key` header. Retries and error
envelopes are [Day 37](../../Phase_4_Tools_and_MCP/Day_037_robust_tool_execution/robust_tool_execution.md)'s;
the key is what makes a retried effect safe.

### 5. Replay and fork

Every checkpoint stays on disk, so you can rewind a finished run to debug it. Here a two-node run on
#96 read the wrong doc, then answered from it:

```mermaid
flowchart LR
    C0["0: input"] --> C1["1: read doc"] --> C2["2: answer"]
    C1 -.->|"update_state: fix the doc"| F1["1': right doc"]
    F1 --> F2["2': new answer"]
```

`get_state_history(cfg)` lists the checkpoints, newest first. Invoking `None` with an old checkpoint's
`.config` **replays**: the steps after it run again, and a model in them is called and billed again.
`update_state(snapshot.config, values, as_node=...)` **forks**: it writes a new checkpoint from the old one
and returns its config. The old branch stays as it was.

## The code

```python
# script_id: day_054_langgraph_durability/crash_and_resume
# run: runs · uv add langgraph langgraph-checkpoint-sqlite
import operator
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

TMP = Path(tempfile.mkdtemp())  # removed at the end
tracker = []    # stand-in for Orbit's tracker: the comments it holds

class State(TypedDict):
    steps: Annotated[list[str], operator.add]  # each node appends

def run_once(key, effect):  # R3's act node uses the same idea
    with closing(sqlite3.connect(TMP / "effects.sqlite")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS effects (key TEXT PRIMARY KEY)")
        if db.execute("SELECT 1 FROM effects WHERE key = ?", (key,)).fetchone():
            return "skipped"
        effect()
        db.execute("INSERT INTO effects VALUES (?)", (key,))
    return "posted"

def search(state):
    return {"steps": ["search: #1 has the same symptom"]}

def comment(state):
    body = "Known bug, fixed in 3.0.3"
    key = f"issue-96/post_comment/{body}"  # thread_id / action / args
    did = run_once(key, lambda: tracker.append(body))
    if did == "posted":  # stand-in for a redeploy right after posting
        raise RuntimeError("worker killed before step 2 was saved")
    return {"steps": [f"comment: {did}"]}

def build(saver):
    g = StateGraph(State).add_sequence([search, comment])  # search -> comment
    g.add_edge(START, "search")
    g.add_edge("comment", END)
    return g.compile(checkpointer=saver)

cfg = {"configurable": {"thread_id": "issue-96"}, "recursion_limit": 10}
db = str(TMP / "checkpoints.sqlite")
with SqliteSaver.from_conn_string(db) as saver:
    try:
        build(saver).invoke({"steps": []}, cfg, durability="sync")
    except RuntimeError as err:
        print("run 1:", err)
with SqliteSaver.from_conn_string(db) as saver:  # a fresh process
    app = build(saver)
    print("saved:", app.get_state(cfg).values["steps"])
    print("next: ", app.get_state(cfg).next)
    out = app.invoke(None, cfg, durability="sync")  # None = resume
    print("run 2:", out["steps"])
print("comments on #96:", len(tracker))
shutil.rmtree(TMP)
```

```text
run 1: worker killed before step 2 was saved
saved: ['search: #1 has the same symptom']
next:  ('comment',)
run 2: ['search: #1 has the same symptom', 'comment: skipped']
comments on #96: 1
```

The second graph never ran step 1, yet its result was in the file. The comment node ran twice, and on
the second run the ledger said `skipped`, so one comment went through. Post without `run_once` and
the tracker ends with two.

## Quick check

```toy quiz
{"questions": [
  {"q": "A LangGraph agent posts a comment in step 2, then its worker is killed before step 2's checkpoint is saved. You resume on the same thread_id. What happens to step 2?",
   "options": ["It's skipped, because the comment was already posted", "It runs again from its first line, so the comment posts again unless the effect has an idempotency key", "The whole run starts over from step 1"],
   "answer": 1, "why": "A resume starts from the last saved checkpoint, so the step that died runs again. The checkpointer knows nothing about the outside world; only a key makes the repeat harmless."},
  {"q": "After a crash you resume a LangGraph thread by calling invoke with the original input instead of None. A state list with an append reducer now holds the first step twice. Why?",
   "options": ["The checkpointer saved step 1 twice", "New input on an existing thread starts the graph again from the top, on top of the saved state", "The reducer is broken and must be removed"],
   "answer": 1, "why": "None means continue from the last checkpoint; new input means a new pass through the graph on the same thread. The append reducer then adds the first step again."},
  {"q": "Your agent posts a comment, then records its idempotency key in a local ledger. The process dies between the two. What happens on resume, and what closes the gap?",
   "options": ["It posts once; the checkpoint covers it", "It posts again; send the key to an API that refuses a repeat", "It posts again; switch to PostgresSaver"],
   "answer": 1, "why": "The effect and the ledger write are in two systems, so a crash between them loses the record. Only the remote side can check the key and the effect together. A different checkpointer doesn't change this."}
]}
```

<details><summary>Go deeper: the time-travel drill</summary>

A finished run on issue #96 gave a wrong answer. Its graph is `read_doc` → `answer`, with the page
in a `doc` field. It's a 3.x issue, but `read_doc` picked `environment-variables-2x`, a 2.x page.
Rewind it, fix the one bad step and rerun only the tail:

```python
# script_id: day_054_langgraph_durability/fork_drill
# fragment
history = list(app.get_state_history(cfg))         # newest first
bad = next(s for s in history if s.next == ("answer",))
fork = app.update_state(bad.config, {"doc": "configuration-reference"},
                        as_node="read_doc")         # as if read_doc wrote it
fixed = app.invoke(None, fork)                       # runs only "answer"
```

1. Find the checkpoint whose `.next` is the step after the mistake.
2. Call `update_state` with the corrected value. `as_node` tells LangGraph which node "wrote" it, so
   routing goes on from there.
3. Invoke `None` with the **returned** config, not the old one.

Two things trip people up. `update_state` passes values through the reducers, so a list field with
an append reducer gets your list appended, not swapped in. For a message list, reuse the bad message's
`id`; the messages reducer then replaces it. And a fork rewinds your state, never the world: a
comment the bad run posted is still on the issue. History only grows: the old branch stays, and
[Day 58](../Day_058_debugging_agents/debugging_agents.md) reads the same history to find failures.

</details>

## Next

The agent now survives a crash, but nothing stops it posting a comment nobody checked; that's
[Day 55: Human-in-the-Loop: Approvals, Edits & Feedback](../Day_055_human_in_the_loop/human_in_the_loop.md).
