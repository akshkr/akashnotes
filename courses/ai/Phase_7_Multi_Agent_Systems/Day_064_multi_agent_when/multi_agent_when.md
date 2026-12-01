# Multi-Agent Systems: When (Not) to Use Them

To find out if issue #227 is a duplicate, Atlas needs two symptoms from 8,605 words of logs. One agent
reads those 32,444 tokens and then sends them again on every later call. A second agent could read the
logs and pass on a short memo, but every agent you add costs calls and is one more place to lose a fact.

## The big picture

```mermaid
flowchart TD
    I["Issue #227: 32,444 tokens of logs"] --> O["One agent reads it, searches, decides"]
    O -->|"sends the log again on every call"| A1["Answer"]
    I --> R["Helper reads it once"]
    R -->|"a 100-word memo"| D["Decider searches, decides"]
    D --> A2["Answer"]
```

A **multi-agent system** is several agents working on one task, each with its own instructions, tools and
item list. A **helper** (or sub-agent) is an agent started for one piece of the task. **Context isolation**
means each agent's list holds only its own brief (the job it was given) and work, and only a short
report crosses back. That's the benefit you pay for, so split only when keeping something out of the
decider's context is worth the extra calls.

> **Coming from Software Engineering?** It's a function that returns a value instead of writing to global
> state: the caller gets the result, never the callee's scratch work.

## How to decide

### 1. Count the tokens by hand

Issue #227 is 32,444 tokens in `o200k_base`, counted as on
[Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md). Assume the task or a brief adds about 50
tokens, each search and its three titles add 80, and a memo is 120. Leave out instructions and tool specs.

| Agent | Input tokens, call by call | Total |
|---|---|---|
| One agent: the issue, then two searches | 32,500 · 32,580 · 32,660 | 97,740 |
| Helper 1, log reader: brief + the issue | 32,500 | 32,500 |
| Helper 2, searcher: brief + memo, two searches | 170 · 250 · 330 | 750 |
| Manager (the decider): task, then the memo, then the three titles found | 50 · 170 · 250 | 470 |

The split makes 7 calls instead of 3 and sends 33,720 tokens instead of 97,740. The decider's biggest input
falls from 32,660 to 250. Prompt caching ([Day 18](../../Phase_2_Building_with_LLM_APIs/Day_018_cost_latency_caching/cost_latency_caching.md))
bills a re-sent log at a tenth of the price, which narrows the bill gap but leaves the context as full.

Now count issue #22, 131 tokens long. One agent sends 180 · 260 · 340 = 780. The split sends
180 + 750 + 470 = 1,400 over 7 calls, and its memo is almost as long as the issue. The searcher saves
little even on #227: search results are 80 tokens, too small to be worth hiding.

### 2. Four ways to wire agents

```mermaid
flowchart TD
    subgraph SUP["Supervisor (Day 66)"]
        S["Manager model"] -->|"assigns work, merges results"| SW["Workers"]
    end
    subgraph AAT["Agent as a tool (Day 65)"]
        L["Lead agent"] -->|"brief in, memo out"| H["Helper"]
    end
    subgraph HND["Handoff (Day 65)"]
        T["Triage agent"] -->|"passes the whole chat"| P["Specialist"]
    end
    subgraph NET["Network"]
        N1["Peer"] <-->|"messages"| N2["Peer"]
        N2 <-->|"messages"| N3["Peer"]
    end
    SUP ~~~ AAT ~~~ HND ~~~ NET
```

They differ in who holds control: a supervisor
([Day 66](../Day_066_supervisor_parallel_workers/supervisor_parallel_workers.md)) and a lead keep it, a
handoff ([Day 65](../Day_065_handoffs_agents_as_tools/handoffs_agents_as_tools.md)) gives it away, and a
network has no one in charge. When your code fixes the steps instead, it's a
[Day 41 workflow](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md), not a
multi-agent system.

### 3. Context isolation: what you're buying

```mermaid
sequenceDiagram
    participant C as Your code
    participant R as Log reader
    participant D as Decider
    C->>R: brief + all of issue #35;227 (about 32,500 tokens)
    R-->>C: memo: symptoms, error codes, versions
    Note over C: cut to 100 words in code
    C->>D: task + memo (about 170 tokens)
    D->>D: search older issues
    D-->>C: Duplicate of #35;87
```

Three rules keep the boundary useful. The brief names what to report and what to skip. Your code caps the
report's length, since a prompt can only ask. The report cites ids (issue numbers, doc ids) instead of
pasting text, so the decider can check a claim.
[Day 49](../../Phase_6_Agents/Day_049_context_engineering/context_engineering.md) trims one agent's list
after the fact; isolation keeps the log out of the decider's list from the start.

### 4. How multi-agent systems fail

| Failure | What you see | Guard |
|---|---|---|
| Lost at the boundary | A correct memo leaves out the line that mattered | A brief with scope; ids the decider can check |
| Errors compound | Each agent looks right; the chain often isn't | Fewer hand-offs; typed reports checked in code |
| Duplicated work | Two helpers run the same searches | One owner per source; non-goals in each brief |
| Loops | Agents hand work back and forth | A step cap per agent and a round cap overall |
| Cost blow-up | 7 calls where 3 would do | Cap the helpers; report $ next to success |

Errors compound because they multiply. Three hand-offs that each keep the key fact 95% of the time keep it
all the way only 0.95 × 0.95 × 0.95 ≈ 86% of the time.

> **Watch out:** A memo carries only what its brief asked for. Brief the log reader "list the errors" and
> it can drop the slow pickups under load, which log no error code but are the symptom that matches #87.

### 5. The decision, applied to #227

```mermaid
flowchart TD
    Q1{"Does one agent fail a measured check?"} -->|"no"| K["Keep one agent (Day 48)"]
    Q1 -->|"yes"| Q2{"Can you list the steps in advance?"}
    Q2 -->|"yes"| W["Workflow (Day 41)"]
    Q2 -->|"no"| Q3{"Is the decider full of reading it needs only the gist of?"}
    Q3 -->|"no"| C["Fix tools and context first (Day 49)"]
    Q3 -->|"yes"| S["Split: a helper reads, the decider gets a memo"]
```

| You see | Do |
|---|---|
| One agent passes its eval ([Day 59](../../Phase_6_Agents/Day_059_evaluating_agents/evaluating_agents.md)) | Keep it |
| Old results pile up over a long run | Clear or compact them (Day 49) |
| One big read, of which the decider needs a few lines | An isolated helper |
| Independent threads of research | A supervisor and parallel workers (Day 66) |
| A specialist should own the rest of the chat | A handoff (Day 65) |

For #227, one agent is over [Day 48](../../Phase_6_Agents/Day_048_first_agent/first_agent.md)'s 20,000-token
budget from its first call, and which searches it needs depends on what the log says. It pays for over
32,000 tokens on each call to use two symptoms. Clearing can't help, since it needs that log to decide,
and reading it is independent of the search. So it gets one log reader and no searcher. Issue #22 fits
every budget and has nothing to isolate, so it keeps one agent.

## The code

```python
# script_id: day_064_multi_agent_when/one_vs_two
# run: needs key · uv add openai
import json
import os
from pathlib import Path
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
with open(DATA_DIR / "issues" / "issues.jsonl", encoding="utf-8") as f:
    ISSUES = {i["id"]: i for i in map(json.loads, f)}
client = OpenAI()

def search_issues(query):  # stand-in: Day 27 builds real search
    words = query.lower().split()
    def hits(issue):  # how many query words its title contains
        return sum(w in issue["title"].lower() for w in words)
    older = [i for i in ISSUES.values() if i["id"] < 227]
    top = sorted(older, key=hits, reverse=True)[:3]
    return {i["id"]: i["title"] for i in top}
SEARCH = {"type": "function", "name": "search_issues", "strict": True,
          "description": "The 3 older Orbit issues whose titles best match.",
          "parameters": {"type": "object", "additionalProperties": False,
                         "properties": {"query": {"type": "string"}},
                         "required": ["query"]}}

def run_agent(task, tools=None, max_steps=5):  # Day 48's loop, short
    items = [{"role": "user", "content": task}]  # a fresh list per agent
    used = []  # the usage of each model call
    extra = {"tools": tools} if tools else {}
    for _ in range(max_steps):
        resp = client.responses.create(model=MODEL, input=items, **extra)
        used.append(resp.usage)
        items += resp.output
        calls = [c for c in resp.output if c.type == "function_call"]
        if not calls:
            return resp.output_text, used
        for c in calls:
            found = search_issues(**json.loads(c.arguments))
            items.append({"type": "function_call_output",
                          "call_id": c.call_id, "output": json.dumps(found)})
    return "[partial: max_steps]", used

def report(name, answer, decider, used):
    tokens_in = sum(u.input_tokens for u in used)
    tokens_out = sum(u.output_tokens for u in used)
    cost = (tokens_in * 0.10 + tokens_out * 0.50) / 1e6  # luna, 2026-11
    peak = max(u.input_tokens for u in decider)
    print(f"{name}: {len(used)} calls, {tokens_in:,} in, {tokens_out:,} out,"
          f" ${cost:.4f}, decider peak {peak:,}, success={'#87' in answer}")

LOG = f"Orbit issue #227: {ISSUES[227]['title']}\n\n{ISSUES[227]['body']}"
TASK = ("Is this Orbit issue a duplicate? Search older issues, then end "
        "with 'Duplicate of #N' (the oldest match) or 'Not a duplicate'.")
BRIEF = ("List this issue's symptoms, error codes and versions in at "
         "most 100 words. Facts only: no causes, no fixes.")

answer, used = run_agent(f"{TASK}\n\n{LOG}", [SEARCH])
report("one agent", answer, used, used)  # it is its own decider
memo, reader = run_agent(f"{BRIEF}\n\n{LOG}")  # only the helper sees the log
memo = " ".join(memo.split()[:100])  # the cap, enforced in code
answer, decider = run_agent(f"{TASK}\n\nMemo on #227: {memo}", [SEARCH])
report("two agents", answer, decider, reader + decider)
```

```text
Output pending: filled from a recorded run.
```

Look for the two-agent run's decider peak at a few hundred tokens instead of over 32,000, and for both
runs naming #87. If one agent costs less and succeeds as often on your issues, keep one agent.

Cost: under $0.02 on gpt-6-luna for both runs, mostly the log, sent four times (estimated from step 1's
counts). `report` uses list prices, so it ignores the cache discount (prices as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A manager agent with two helpers answers short support tickets as well as one agent did, at twice the tokens. What should you do?",
   "options": ["Keep the split; more agents are more robust", "Go back to one agent: the tickets are small, so there is nothing to isolate", "Add a third helper to check the other two"],
   "answer": 1, "why": "Isolation pays when a big read would otherwise sit in the deciding agent's context. On short inputs a split only adds calls, cost and hand-offs."},
  {"q": "A helper reads a long log and returns a memo with no mistakes in it, yet the agent that decides never hears about one of the log's two symptoms. What's the likely cause?",
   "options": ["The decider's context window is too small", "The brief didn't ask for that symptom, so the memo left it out", "The helper used a different model"],
   "answer": 1, "why": "A memo carries only what its brief asked for. The deciding agent can't know about a fact that never crossed the boundary."},
  {"q": "Prompt caching cuts the cost of re-sending a 32,000-token log on each agent call by 90%. Does that remove the reason to give the log to a helper?",
   "options": ["Yes: the cost problem is solved", "No: the bill falls, but the agent still reasons over the whole log on every call", "No: caching doesn't work on tool results"],
   "answer": 1, "why": "Caching changes the price, not what the model reads. Isolation keeps the deciding agent's context small, which is the real benefit."}
]}
```

## Next

Today your code wired the helper by hand; [Day 65: Handoffs & Agents-as-Tools](../Day_065_handoffs_agents_as_tools/handoffs_agents_as_tools.md)
lets one agent consult another like a tool, or hand it the conversation.
