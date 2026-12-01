# Human-in-the-Loop: Approvals, Edits & Feedback

Atlas drafts a reply to Orbit issue #22 that promises a fix nobody has planned. The issue is two workers running one transcode, and the real cause is a lease that runs out, as in #4. Posted, the reply lands in the reporter's inbox, and a public comment can't be unsent.

## The big picture

```mermaid
flowchart TD
    P["Agent proposes post_comment"] --> G{"Risky?"}
    G -->|"no"| R["Tool runs"]
    G -->|"yes"| S["Run pauses and is saved"]
    S --> H{"Person decides"}
    H -->|"approve"| R
    H -->|"edit"| E["Tool runs with the edited fields"]
    H -->|"reject, or no answer in time"| N["Nothing runs; the agent hears why"]
```

**Human-in-the-loop** means a person checks a step before it runs. The agent only proposes; a risky call waits for a person to approve, edit or reject it. The wait is an **interrupt**: the graph saves the paused run and returns, so nothing sits blocked. When the answer comes, you **resume** the run from exactly that point.

> **Coming from Software Engineering?** It's a deploy pipeline with a manual approval step: the pipeline's state is saved, no runner waits, and clicking Approve carries on from that step.

## How it works

### 1. Three outcomes by hand

The agent proposes `post_comment(issue_id=22, body="Looks like a Redis broker locking bug; fixed next release.")`. Here is what each answer does:

| Decision | What runs | The tracker gets | The agent hears |
|---|---|---|---|
| approve | `post_comment` with the draft | the draft, once | an ok envelope |
| edit | `post_comment` with the person's body | the edited body, once | an ok envelope with the edited fields |
| reject, with a reason | nothing | nothing | a denied envelope with the reason |

The tracker changes only after the decision. A reject still answers the call with [Day 37's denied envelope](../../Phase_4_Tools_and_MCP/Day_037_robust_tool_execution/robust_tool_execution.md), carrying the person's reason. That reason is feedback: the agent doesn't retry the same call, but it can revise the draft and ask again. An edit may change the fields the agent proposed, never add one; an edit that adds `"close": true` becomes a reject.

### 2. Pause with interrupt(), resume with Command

`interrupt(request)` inside a node saves the run and hands `request` to your app. `Command(resume=answer)` continues it. Both need a checkpointer and a `thread_id`, from [Day 54](../Day_054_langgraph_durability/langgraph_durability.md).

```mermaid
sequenceDiagram
    participant A as Your app
    participant G as Graph
    participant C as Checkpointer
    participant P as Person
    A->>G: invoke(draft) on thread t22
    G->>C: interrupt(request): save the run
    G-->>A: result with __interrupt__
    Note over A,C: the process can exit, and nothing waits
    P->>A: edit the body, hours later
    A->>G: invoke(Command(resume=edit)) on t22
    C-->>G: load the saved run
    Note over G: approval re-runs, and interrupt() returns the edit
```

Passing a `Command` instead of new input tells LangGraph to continue thread `t22`, not start over. Any process can find the paused run: `app.get_state(cfg).next` names the waiting node.

> **Watch out:** The paused node runs twice: on resume, LangGraph starts it again from its first line, and only then does `interrupt()` return the answer. Anything above `interrupt()` runs again, so keep side effects after it, or make them idempotent ([Day 54](../Day_054_langgraph_durability/langgraph_durability.md) owns that).

### 3. Ask only when the risk is real

A person who approves fifty harmless calls a day starts approving without reading. So a policy, written as plain rules, decides which calls wait:

| Proposed call | Gate | Why |
|---|---|---|
| `add_label(22, "comp:core")` | auto-approve, still logged | low risk |
| `add_label(20, "severity:S1")` | ask a person | the label names S1 |
| `post_comment(22, …)` | ask a person | public; can't be unsent |
| a tool the policy doesn't know | ask a person | fail closed |

**Fail closed** means that when in doubt, the answer is no. Each request carries an `expires_at` time, 4 hours out in R3. If no one answers by then, the run resumes with a reject, never an approve. A malformed answer counts as a reject too.

### 4. Write every decision down

Each decision becomes one line in an append-only audit log (timestamp illustrative):

```json
{"ts": "2026-12-01T10:15:02+00:00",
 "request_id": "t22:0:post_comment", "tool": "post_comment",
 "args": {"issue_id": 22, "body": "Looks like a Redis broker locking bug; ..."},
 "decision": "edit",
 "edited_args": {"issue_id": 22, "body": "Same cause as #4: ..."},
 "reviewer": "devon-li", "reasons": ["public comment; cannot be unsent"]}
```

The `request_id` is built from the thread, the call's position and the tool, so it's the same on every re-run. The log writes each id once, and it answers "who let the agent say that?" months later.

## Try it

```toy flow-stepper
{"title": "Follow one edited approval",
 "hint": "One path: the person edits. Approve would post the draft; reject posts nothing.",
 "actors": ["agent", "graph", "person", "tracker"],
 "model": "agent",
 "steps": [
  {"from": "agent", "to": "graph", "label": "propose a comment", "note": "post_comment(#22, draft). The draft promises a fix next release; nobody planned one."},
  {"from": "graph", "to": "person", "label": "approval request", "note": "Request t22:0:post_comment. interrupt() saves the run in the checkpointer. The process can exit; nothing waits."},
  {"from": "person", "to": "graph", "label": "edit the body", "note": "devon-li, hours later: Command(resume=...) on thread t22. The approval node starts again from its first line."},
  {"from": "graph", "to": "tracker", "label": "post_comment(#22, edited body)", "note": "Only fields the agent proposed may change."},
  {"from": "tracker", "to": "graph", "label": "posted, once", "note": "The audit log gets one line: the request id, edit, devon-li."},
  {"from": "graph", "to": "agent", "label": "ok, edited", "note": "The agent's model reads this envelope on its next turn. On a reject, it reads the person's reason as feedback instead."}
 ]}
```

Press **Next message** one step at a time. The run stops at message 2 with nobody waiting, and comes back at message 3 with the approval node starting over. The model turns stay at 0 until message 6: a paused run calls no model, however long the person takes.

## The code

```python
# script_id: day_055_human_in_the_loop/approve_comment
# run: runs · uv add "langgraph>=1.2,<2"
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

AUDIT = []  # stand-in: R3 appends to .atlas/audit.jsonl

class State(TypedDict):
    args: dict      # the proposed post_comment call
    decision: dict  # the person's answer

def approval(state: State) -> dict:
    print("approval node starts")  # prints twice: the node re-runs on resume
    request = {"request_id": "t22:0:post_comment", "tool": "post_comment",
               "args": state["args"],
               "reasons": ["public comment; cannot be unsent"]}
    decision = interrupt(request)  # pause here; resume returns the answer
    extra = set(decision.get("edited_args", {})) - set(state["args"])
    if extra:  # an edit may change fields, never add one
        decision = {**decision, "action": "reject", "reason": f"added {extra}"}
    AUDIT.append({"request_id": request["request_id"], **decision})
    return {"decision": decision}

def post_comment(state: State) -> dict:
    decision = state["decision"]
    if decision["action"] != "reject":  # a reject posts nothing
        args = {**state["args"], **decision.get("edited_args", {})}
        print(f"posted on #{args['issue_id']}: {args['body']}")
    return {}

g = StateGraph(State)
g.add_node("approval", approval)
g.add_node("post_comment", post_comment)
g.add_edge(START, "approval")
g.add_edge("approval", "post_comment")
g.add_edge("post_comment", END)
app = g.compile(checkpointer=InMemorySaver())  # holds the paused run
cfg = {"configurable": {"thread_id": "t22"}}

draft = {"issue_id": 22,  # stand-in: Day 53's agent drafts this with a model
         "body": "Looks like a Redis broker locking bug; fixed next release."}
out = app.invoke({"args": draft}, cfg)
request = out["__interrupt__"][0].value
print("paused before", request["tool"], "->", request["reasons"][0])
print("waiting at:", app.get_state(cfg).next)

answer = {"action": "edit", "reviewer": "devon-li",  # typed in by a person
          "edited_args": {"body": "Same cause as #4: the lease runs out "
                                  "mid-transcode. Try ORBIT_LEASE=1200."}}
app.invoke(Command(resume=answer), cfg)
print("audit:", len(AUDIT), "line:", AUDIT[0]["request_id"],
      AUDIT[0]["action"], "by", AUDIT[0]["reviewer"])
```

```text
approval node starts
paused before post_comment -> public comment; cannot be unsent
waiting at: ('approval',)
approval node starts
posted on #22: Same cause as #4: the lease runs out mid-transcode. Try ORBIT_LEASE=1200.
audit: 1 line: t22:0:post_comment edit by devon-li
```

"approval node starts" prints twice, yet the comment posts once and the audit holds one line, because both sit after `interrupt()`. The full version, with risk rules, `expires_at` and a JSONL audit log, is `make_approval_node()` in `atlas/ship/approvals.py` in [the R3 folder](../../releases/r3/).

## Quick check

```toy quiz
{"questions": [
  {"q": "A LangGraph approval node posts a Slack note saying 'review needed', then calls interrupt(). Reviewers get two notes per request. Why?",
   "options": ["The checkpointer saved the run twice", "On resume, the node runs again from its first line", "The reviewer resumed the run twice"],
   "answer": 1, "why": "Code above interrupt() runs before the pause and again on resume; move the side effect after it or make it idempotent."},
  {"q": "An approval request for a public comment gets no answer before its expiry time. What should happen?",
   "options": ["Post it: silence means no objection", "Keep waiting with no limit", "Treat it as a reject, and tell the agent why"],
   "answer": 2, "why": "Fail closed: a late or missing answer is a no, so nothing public goes out unreviewed."},
  {"q": "A reviewer edits a proposed post_comment call and adds a new field, close_issue: true. What should the approval node do?",
   "options": ["Reject it: an edit may change proposed fields, not add new ones", "Apply it, since a person wrote it", "Ask the model whether to apply it"],
   "answer": 0, "why": "Limiting edits to the proposed fields keeps an approval from turning into a different, unreviewed action."}
]}
```

## Next

Today's gates are hand-built on LangGraph; [Day 56: The OpenAI Agents SDK](../Day_056_openai_agents_sdk/openai_agents_sdk.md) gives you an agent loop with tools, handoffs and approvals built in.
