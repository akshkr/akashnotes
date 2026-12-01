# Practical Interviews: Coding, Take-Homes & DSA

A blank file and an interviewer watching can stall someone who shipped five releases. Each release started
from a scaffold, so you know the tool loop by sight, not by heart. Practical rounds test whether you can
build a small, correct LLM feature quickly while you explain your choices.

## The big picture

```mermaid
flowchart TD
    L["Live coding"] -->|"graded on"| L1["A feature that runs, is checked, and is explained aloud"]
    T["Take-home"] -->|"graded on"| T1["Scope, an eval with a number, a README"]
    B["Deep-dive and behavioral"] -->|"graded on"| B1["What you did, and what it measured"]
    L1 --> K["Three katas, and talking while you type"]
    T1 --> X["A time box: what to cut, what to keep"]
    B1 --> S["STAR stories from R1–R5"]
```

Each round type grades a different slice, and each slice has its own drill. A **kata** is a short exercise
you repeat until you can write it cold. A **take-home** is a small project you build alone before a deadline.
A **STAR story** answers a behavioral question in four parts: Situation, Task, Action, Result.

> **Coming from Software Engineering?** A take-home is a pull request reviewed by strangers: the README is
> its description, and the eval is its test suite.

## How it works

### 1. Know what each round checks

| Round | What you do | What earns credit |
|---|---|---|
| Live LLM coding | Build a small feature while they watch | It runs, it's checked, and you say why |
| Take-home | Build alone, before a deadline | A one-command run, an eval with its sample size, a README |
| Project deep-dive | Walk through one release | Your decisions, its numbers, what you'd change |
| Behavioral | Tell stories about your work | What *you* did, and a number that shows it worked |

First-role loops often add a data-structures-and-algorithms (DSA) round. This course doesn't teach it, so
keep a daily timed habit with any problem list grouped by pattern. When an offer comes, negotiate the whole
package, not only base pay, and get it in writing before you accept.

### 2. Drill three katas

Each kata is a day you've already built, shrunk to interview size. Practise each on a 20-minute timer with
no notes, until you can write it twice in a row without looking anything up.

| Kata | The prompt | The graded detail | Built on |
|---|---|---|---|
| 1. Extract | "Turn this issue into a typed record, and tell me how good it is." | A per-field score on a few labelled issues, not one demo | [Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md), [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md) |
| 2. Tool loop | "Give the model a `get_issue` tool. Is issue 145 a duplicate?" | Arguments arrive as a JSON string; every `call_id` gets an output; a turn cap | [Day 35](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md) |
| 3. RAG | "Answer from these docs pages, with citations." | Strike any claim whose source you never retrieved | [Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md) |

Interview size means a schema smaller than `IssueRecord`, a few records typed in, and no framework. Four
fields you can defend beat a long schema you can't.

### 3. Talk while you type

Silence reads as being stuck, even when you're thinking well. Use the same five moves in every live round,
here traced through kata 2:

| Move | In kata 2, you say |
|---|---|
| Restate | "One tool, `get_issue`. The output is an answer with the original's title and state." |
| Ask | "Can one question need two lookups? Should I cap the turns?" |
| Build the simplest version | "One tool and a cap of 5 turns. No retries or async yet." |
| Run it and read it aloud | "Turn 1 fetched 145, turn 2 fetched 143, then it answered." |
| Name the next fixes | "A test with a fake client, a token budget, then a second tool." |

Ask whether an AI coding assistant is allowed. If it is, say when you use it, and be ready to explain every
line it wrote ([Day 60](../../Phase_6_Agents/Day_060_coding_agents_skills/coding_agents_skills.md)).

### 4. Box the take-home

Here is a mock prompt: suggest up to 3 earlier Orbit issues that a new issue may duplicate, with an
evaluation, in 3 hours. A **time box** gives each phase a fixed slice of the clock:

```mermaid
flowchart TD
    A["Read the prompt, ask one question: 15 min"] --> B["Baseline, end to end: 40 min"]
    B --> C["An eval with a number: 40 min"]
    C --> D["Harden: tests and errors: 30 min"]
    D --> E["README: decisions, failures, next steps: 30 min"]
    E --> F["Buffer: 25 min"]
```

The eval comes before polish, because a number and a README are what a grader can check fastest.

| Cut first | Never cut |
|---|---|
| A UI, Docker, a database, an agent framework | An eval with a number and its sample size |
| A second backend before the first is measured | A one-command run that works on a fresh clone |
| Clever prompt tuning | Known failures, listed in the README |

> **Watch out:** if the eval looks too good, check for leakage first: the query issue itself, or issues filed
> after it, sitting in the search pool. Filter them out in the search, not in the eval.

### 5. Turn R1–R5 into STAR stories

A story may claim only what the release does, and its number comes from your own recorded run:

| Likely question | Release | The story | The number from your run |
|---|---|---|---|
| "Unreliable output?" | [R1](../../releases/r1/) | Records that fail their checks are re-asked, under a budget stop | All-6-fields pass rate on held-out issues; $ per 1k issues |
| "A choice you measured?" | [R2](../../releases/r2/) | Vector search against hybrid search plus a reranker | recall@5 for each, on 20 test queries |
| "Agent reliability?" | [R3](../../releases/r3/) | Killed mid-write, it resumes without posting twice | Duplicate comments after one kill and resume |
| "Security?" | [R4](../../releases/r4/) | Injected issues run the whole pipeline; nothing is written before approval | Attack success rate on 6 injection fixtures |
| "An incident?" | [R5](../../releases/r5/) | A provider-outage drill on staging | Seconds to detect and to mitigate |

Say "I" for your own actions, and give the sample size: "4 of 5 cases", not "80%". The resume side of
these numbers is [Day 63](../../Phase_6_Agents/Day_063_career_checkpoint/career_checkpoint.md).

## One example

Kata 2, typed from memory. The prompt: *two Orbit issues and a `get_issue` tool; is issue 145 a duplicate,
and if so, what are the original's title and state?* It takes two lookups, 145 and then 143, and the model
can't know it needs 143 until it reads 145: you need the loop.

```python
# script_id: day_098_practical_interviews/kata_tool_loop
# run: needs key · uv add "openai>=3.46,<4"
import json
import os

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
MAX_TURNS = 5

ISSUES = {  # stand-in: 2 Orbit issues typed in; R3 reads the tracker
    143: {"title": "3.1.0: reconnect storm after Redis failover, thousands "
          "of connections and an ORB-1001 flood take Redis down again",
          "state": "closed", "duplicate_of": None},
    145: {"title": "Redis CPU pegged at 100% after Sentinel failover; "
          "workers never recover", "state": "closed", "duplicate_of": 143},
}
GET_ISSUE = {
    "type": "function", "name": "get_issue", "strict": True,
    "description": "Fetch one Orbit issue by its number.",
    "parameters": {"type": "object", "required": ["issue_id"],
                   "properties": {"issue_id": {"type": "integer"}},
                   "additionalProperties": False},
}

def get_issue(issue_id: int) -> dict:
    return ISSUES.get(issue_id, {"error": f"no issue {issue_id}"})

def run_tool_loop(question: str) -> str:
    client = OpenAI()
    items = [{"role": "user", "content": question}]
    for turn in range(1, MAX_TURNS + 1):  # the cap: one model call per turn
        resp = client.responses.create(
            model=MODEL, input=items, tools=[GET_ISSUE])
        items += resp.output  # the model's calls go back first
        calls = [item for item in resp.output if item.type == "function_call"]
        if not calls:
            return resp.output_text  # no call: the model has answered
        for call in calls:  # answer every call, matched by call_id
            args = json.loads(call.arguments)  # a JSON string
            print(f"turn {turn}: {call.name}({call.arguments})")
            items.append({"type": "function_call_output",
                          "call_id": call.call_id,
                          "output": json.dumps(get_issue(**args))})
    return f"[stopped: {MAX_TURNS} turns without an answer]"

print(run_tool_loop("Is issue 145 a duplicate? If so, what are the "
                    "original's title and state?"))
```

```text
Output pending: filled from a recorded run.
```

What to look for: a `get_issue` line for 145, one for 143, then an answer that names #143 and says it's
closed. A missing issue comes back as an error the model can read, so the loop never crashes on a bad id.

Cost: under $0.01 on gpt-6-luna (prices as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "In a take-home, your duplicate-issue finder puts the right original in its top 3 for every test issue on its first run. What do you check first?",
   "options": ["Leakage: whether each query issue, or issues filed after it, sit in the search pool", "Whether a bigger model scores even higher", "Nothing: write the README while the number is good"],
   "answer": 0, "why": "A perfect first score usually means the answer was searchable. Filter the query issue and later issues out of the search itself, so the product and the eval agree."},
  {"q": "In a live tool-loop kata, the model asks get_issue for issue 999, which doesn't exist. What should your code send back?",
   "options": ["Nothing: skip that call_id and ask the model again", "An error message as that call's output, matched by its call_id", "Raise an exception so the interviewer sees the bug"],
   "answer": 1, "why": "Every call needs an output, or the next request is rejected. An error sent as data lets the model recover, or tell the user the issue doesn't exist."},
  {"q": "A behavioral answer ends: 'we improved retrieval a lot'. Which ending holds up in an interview?",
   "options": ["'Retrieval got much better, and users liked it'", "'We tried several search methods and picked the best'", "'I added keyword search and a reranker; recall@5 went from A to B on 20 test queries'"],
   "answer": 2, "why": "It says what you did, names the metric, and gives the sample size, so every follow-up question has an answer."}
]}
```

## Next

The katas and stories get you through the rounds, but a reviewer skimming your GitHub decides whether you
get one: [Day 99: Building Your Portfolio](../Day_099_portfolio/portfolio.md).
