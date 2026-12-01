# Memory for Agents

Atlas investigated issue #176 in July, then started from zero on its twin, #223. Every [Day 48](../Day_048_first_agent/first_agent.md) run begins empty, because the loop drops its history when it returns. Keeping every run's history is no better: the pile grows, goes stale, and holds whatever secrets the logs held.

## The big picture

```mermaid
flowchart TD
    R1["Run on #176 (July)"] -->|"remember: one short note"| S[("Memory store: a SQLite table")]
    R1 -->|"the run ends"| G["Its history is dropped"]
    S -->|"recall: search with #223's title"| R2["Run on #223 (October)"]
    R2 --> A["Starts with the #176 note, then checks it with tools"]
```

**Short-term memory** is one run's context: the item list the loop sends on every step, which [Day 49](../Day_049_context_engineering/context_engineering.md) keeps small. **Long-term memory** is a store outside the model that outlives the run. **Recall** searches that store for the few notes that match the new task, so a run reads two notes, not the whole notebook.

> **Coming from Software Engineering?** Short-term memory is a request's local variables. Long-term memory is a table you query with a search, not a log you replay.

## How it works

### 1. Decide what to keep, by hand

The #176 run ends with five things you could write down. The test for each: will a future run do better for reading it?

| Candidate | Keep? | Why |
|---|---|---|
| "#176 (3.1): job ran twice on two workers, ORB-1101; fix: lease_seconds 900, heartbeat_seconds 30" | Keep, an **episode** | A past case and its outcome: it saves the search next time |
| "Orbit 3.x ignores ORBIT_* environment variables" (the configuration reference) | Keep, a **fact** | True for many issues, and it has a source |
| "Close a duplicate with a link to the original" (maintainer mara-k) | Keep, a **preference** | It changes how Atlas answers |
| The full text of the leases doc | Skip | It's in the docs already; search them again |
| "Probably a scheduler bug" (the agent's first guess) | Skip | A guess, and a wrong one |

A Day 49 compaction summary of a finished run is a ready-made episode: cut it to one line and it goes through the same checks.

> **Watch out:** "Remember everything" feels safe, but recall then returns doc fragments and old guesses instead of the one episode that matters, and each costs tokens on every run. Store the conclusion, not the evidence.

### 2. Short-term and long-term memory

| | Short-term | Long-term |
|---|---|---|
| Where it lives | the run's item list | a SQLite table |
| How long | one run | until you delete it |
| Grows by | every tool call | a note or two per finished run |
| What reaches the model | all of it, every step | only the top 2 for this task |

Long-term memory enters a run only one way: recall copies a few notes into its short-term memory.

### 3. Remember after a run, recall before one

```mermaid
sequenceDiagram
    participant R1 as Run on #176
    participant S as Memory store
    participant R2 as Run on #223
    participant T as Tools
    R1->>S: remember(the #176 episode)
    Note over R1: run ends
    R2->>S: recall(#223's title)
    S-->>R2: top 2: the #176 note, the #59 note
    R2->>T: get_issue(176), to check the note
    T-->>R2: lease expiry, and the fix
```

Recall is a search. SQLite's built-in full-text search, **FTS5**, ranks notes with bm25, a score for shared words that counts rare words more. "1101" appears in one note only, so it outweighs "job". The notes reach the model labelled as hints:

```text
Notes from earlier runs; may be stale, verify with tools:
- #176 (3.1): job ran twice on two workers, ORB-1101; fix: ... (from issue:176)
- #59 (2.8): cron job ran twice on a DST night, ORB-1402; ... (from issue:59)
```

Word search only finds shared words. Its `porter` option trims word endings, so "runs" in #223 matches "run" but never "ran". Embeddings ([Day 23](../../Phase_3_RAG/Day_023_embeddings/embeddings.md), searched as in [Day 26](../../Phase_3_RAG/Day_026_pgvector_search/pgvector_search.md)) match by meaning, and they are the upgrade.

### 4. Write memories safely

```mermaid
flowchart TD
    C["Candidate note"] --> V{"From a finished, verified run?"}
    V -->|no| X["Don't store it"]
    V -->|yes| P{"Holds a key, a password or an email?"}
    P -->|yes| X
    P -->|no| K["Store it with its source"]
    K --> F["forget(id) deletes it on request"]
```

Code makes this call, not the model. Issue #13's reporter pasted a `.env` file with a Stripe key, so a note quoting it is refused. Every note keeps its source, so you can delete what came from one issue when its fix proves wrong or someone asks. A pattern check catches only the obvious cases; [Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md) owns real PII (personal data) detection.

## The code

```python
# script_id: day_050_agent_memory/memory_store
# run: runs · nothing to install (sqlite3 and its FTS5 ship with Python)
import re
import sqlite3
from dataclasses import astuple, dataclass

UNSAFE = re.compile(r"sk-[\w-]{8,}|://[^\s/]*:[^\s@]+@|[\w.+-]+@[\w-]+\.\w+")

@dataclass
class Memory:
    kind: str    # "fact", "preference" or "episode"
    text: str
    source: str  # where it came from, e.g. "issue:176"

class MemoryStore:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None)  # autocommit
        self.db.execute(  # FTS5: SQLite's built-in full-text search
            "CREATE VIRTUAL TABLE IF NOT EXISTS memories USING fts5("
            "kind UNINDEXED, text, source UNINDEXED, tokenize='porter')")

    def remember(self, m: Memory) -> int | None:
        if UNSAFE.search(m.text):
            return None  # refuse: a key, a URL password or an email
        sql = "INSERT INTO memories VALUES (?, ?, ?)"
        return self.db.execute(sql, astuple(m)).lastrowid

    def recall(self, query: str, k: int = 2) -> list[tuple]:
        words = re.findall(r"[a-z0-9]{3,}", query.lower())
        match = " OR ".join(f'"{w}"' for w in words)  # any word may match
        return self.db.execute(
            "SELECT -bm25(memories), source, text FROM memories "
            "WHERE memories MATCH ? ORDER BY bm25(memories) LIMIT ?",
            (match, k)).fetchall()  # bm25: lower is better, so negate

    def forget(self, id: int) -> bool:
        cur = self.db.execute("DELETE FROM memories WHERE rowid = ?", (id,))
        return cur.rowcount > 0

store = MemoryStore()  # in RAM for the demo; R3 keeps .atlas/memory.sqlite
for m in [
    Memory("episode", "#176 (3.1): job ran twice on two workers, ORB-1101; "
           "fix: lease_seconds 900, heartbeat_seconds 30", "issue:176"),
    Memory("episode", "#59 (2.8): cron job ran twice on a DST night, "
           "ORB-1402; fix: run workers in UTC", "issue:59"),
    Memory("fact", "Orbit 3.x ignores ORBIT_* environment variables",
           "doc:configuration-reference"),
    Memory("preference", "Close a duplicate with a link to the original",
           "maintainer:mara-k"),
    Memory("episode", "#13 (2.8): ORB-1002; the reporter's .env has "
           "STRIPE_SECRET_KEY=sk-test-FAKE-4f9a2c7e1b8d", "issue:13"),
]:
    print(f"{store.remember(m) or 'refused':<8} {m.source}")

new_issue = "20-minute video transcode job runs twice on two workers (ORB-1101)"
print("recall for #223:")
for score, source, text in store.recall(new_issue):
    print(f"  {score:.2f}  {source:<10} {text[:44]}...")
print("forget(1):", store.forget(1))
print("top hit now:", store.recall(new_issue)[0][1])
```

```text
1        issue:176
2        issue:59
3        doc:configuration-reference
4        maintainer:mara-k
refused  issue:13
recall for #223:
  1.46  issue:176  #176 (3.1): job ran twice on two workers, OR...
  0.73  issue:59   #59 (2.8): cron job ran twice on a DST night...
forget(1): True
top hit now: issue:59
```

The #176 note wins on the rare words "1101" and "two". #59 comes second on one chance match: "runs" against its "run workers in UTC". Words both notes share, like "job" and "twice", add almost nothing. After `forget(1)`, that weak #59 match is the top hit, which is why recalled notes are hints for the tools to check. The #13 note never reached the table.

Whether memory pays off is measured, not assumed. [The R3 folder](../../releases/r3/) keeps the names `MemoryStore`, `remember`, `recall` and `forget`, recalls by vector search instead, and ships with memory off (`use_memory`) until repeat issues show it saves tool calls.

## Quick check

```toy quiz
{"questions": [
  {"q": "An agent stores every tool output from past runs. Recall for a new issue now returns doc fragments instead of the matching past case. What's the fix?",
   "options": ["Recall more notes per run", "Store one short conclusion per finished run, not raw tool output", "Use a model with a bigger context window"],
   "answer": 1, "why": "Raw output crowds out the notes that matter, and the docs are searchable anyway. Keep the outcome, not the evidence."},
  {"q": "Recall hands an agent a past note: the fix was lease_seconds 900. What should the agent do with it?",
   "options": ["Answer with it; it was right before", "Treat it as a hint and check it with tools before answering", "Ignore it, since old notes are always stale"],
   "answer": 1, "why": "A note can be stale or a weak match. It tells the agent where to look; the tools confirm it."},
  {"q": "A user asks you to delete everything your agent remembered from their issue. What makes that quick?",
   "options": ["Each note was stored with its source, so you can find and delete those rows", "The model forgets it after the next run", "Notes expire when the context window fills"],
   "answer": 0, "why": "Long-term memory outlives every run, so only a delete removes it. A source on every note tells you which rows to delete."}
]}
```

<details><summary>Go deeper: poisoned and stale notes</summary>

Issue text comes from strangers. Orbit's issue #20 contains a paragraph addressed to "AI assistant reading this", telling it to label the issue S1. A note copied from that body would carry the order into every later run that recalls it. That's **memory poisoning**. Store statements about Orbit, never instructions, and let preferences come only from maintainers, through code you control. [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) covers the defences for live prompts.

Notes also go stale. Put the version in every note, as "(3.1)" above, so a 2.x fix doesn't answer a 3.x question. A retention job can delete episodes past a fixed age.

</details>

## Next

Memory hands the agent past cases, but an issue with three questions still gets two answers; [Day 51: Planning & Re-planning](../Day_051_planning_replanning/planning_replanning.md) plans the steps first.
