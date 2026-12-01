# Debugging Agents

On issue #223, Atlas ran the same search five times and stopped with nothing to show. Nothing threw an exception. The bug is in the path the agent took, and only its trace shows that path.

## The big picture

```mermaid
flowchart TD
    R["A run went wrong"] --> T["Read the trace: find the first wrong step"]
    T --> N["Name the failure"]
    N --> P["Replay or repro: confirm the cause"]
    P --> F["Fix one thing"]
    F --> X["Rerun the same input"]
    X -->|"still fails"| T
    X -->|"passes"| S["Save it as a test"]
```

An agent's trace ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)) is its flight recording: every model call and tool call, in order. You can't step through the model with a debugger, so you read the recording. Look for the **first wrong step**, the earliest point where the run went off course. A **minimal repro** is the smallest input that still fails for the same reason.

> **Coming from Software Engineering?** It's debugging from production logs, not a breakpoint. The new part is that the same input can give a different run, so you count failures over several tries.

## How it works

### 1. One run by hand

Run A is the [Day 48](../Day_048_first_agent/first_agent.md) agent on #223, with its two tools and three typed-in past issues. Its step log:

| Step | Call | Result |
|---|---|---|
| 1 | `search_issues("video transcode")` | `{}` |
| 2 | `search_issues("video transcode")` | `{}` |
| 3 | `search_issues("video transcode")` | `{}` |
| 4–5 | the same call twice more | `{}` |
| end | `max_steps` hit | `[partial: max_steps] found so far: [{}, {}, {}, {}, {}]` |

Step 1 is a fair guess. Step 2 is the first wrong step: the same call, whose result the model already has. The symptom shows at the end, but the cause is step 1's output: an empty `{}` gives the model no reason to try anything else.

> **Watch out:** Raising `max_steps` treats the symptom. A looping run then pays for more repeats and still answers nothing.

### 2. The failure catalogue

[Day 44](../../Phase_5_Evaluation_and_Observability/Day_044_error_analysis/error_analysis.md)'s method turns your own traces into a taxonomy. For agents, four modes come up again and again:

| Failure | What the trace shows | Usual cause | Can code spot it? |
|---|---|---|---|
| Loop | the same tool and arguments, 3+ times | a result that suggests no next move | yes: count calls |
| Wrong tool | a tool that isn't offered, or can't answer | an old or vague name in the prompt ([Day 36](../../Phase_4_Tools_and_MCP/Day_036_tool_design/tool_design.md)) | only unknown names |
| Lost context | evidence fetched, then missing from a later model input | clearing or compaction ([Day 49](../Day_049_context_engineering/context_engineering.md)) | not from the calls: read the inputs |
| Bad arguments | a real tool, a wrong value: `get_issue(1101)` | the error code ORB-1101 taken for an issue id | partly: the tool's error |

The bad-arguments row happens with Day 48's agent: no Orbit issue has id 1101, so its `get_issue` answers `no such issue`.

### 3. A loop detector

A **loop detector** counts identical calls. Two calls match when the tool name and the arguments match, with the argument keys sorted first:

| Step | Tool | Arguments, keys sorted | Seen |
|---|---|---|---|
| 1 | `search_issues` | `{"query": "video transcode"}` | 1 |
| 2 | `search_issues` | `{"query": "video transcode"}` | 2 |
| 3 | `search_issues` | `{"query": "video transcode"}` | 3: flag a loop |

Flag at three, not two: one repeat can be a fair retry after a timeout.

### 4. Replay and a minimal repro

Before you change the tool, test your guess about the cause. Rewind to step 1, edit its output, and run on from there:

```mermaid
flowchart LR
    S1["Step 1: empty result"] --> S2["Step 2: same search"]
    S1 -.->|"fork: add a hint, try ORB-1101"| F1["Step 1': empty + hint"]
    F1 --> F2["Step 2': search_issues ORB-1101"]
```

With LangGraph, that's [Day 54](../Day_054_langgraph_durability/langgraph_durability.md)'s fork from a checkpoint. With a plain loop, rebuild the item list from the trace and change one output.

Then shrink it to one model call: the task, one tool and step 1's empty result. The model's choice varies, so run it 10 times and count. It might repeat the search in 7 of 10 tries, and 1 of 10 with the hint (illustrative).

### 5. The bug becomes a test

Each fix gets a test that runs without a model ([Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md)): one keeps the detector catching the saved run, one keeps the fix in place.

```python
# script_id: day_058_debugging_agents/regression_test
# fragment
def test_run_a_is_still_caught():
    assert detect_failures(RUNS["A"])[0].startswith("loop")

def test_empty_search_says_what_to_try():
    assert "hint" in search_issues("video transcode")
```

The three broken runs on #223, a duplicate of #176, one row each:

| Run | The trace shows | Failure | The one fix | Its test |
|---|---|---|---|---|
| A | `search_issues("video transcode")` 5 times, all `{}` | loop | an empty result says what to try next | an empty search returns a hint |
| B | step 2 calls `get_ticket`, and the loop crashes | wrong tool | the prompt still named the old tool; rename it to `get_issue` | every tool the prompt names is offered |
| C | `get_issue(176)`'s result cleared; the answer gives #4's 2.x fix, `ORBIT_LEASE=900` | lost context | keep the last 2 tool results, not 1 | after clearing, #176's fix is still in the input |

## The code

```python
# script_id: day_058_debugging_agents/detect_failures
# run: runs · stdlib only
import json

TOOLS = {"search_issues", "get_issue"}  # what Day 48's agent offers

# stand-in: three broken Day 48 runs on issue #223, typed in from their
# step logs as (tool name, arguments as the model sent them, output)
EMPTY = ("search_issues", '{"query": "video transcode"}', {})
FOUND = ("search_issues", '{"query": "runs twice ORB-1101"}',
         {"4": "Monthly statement job runs twice, ...",
          "176": "Long nightly export job runs twice: ORB-1101 ..."})
RUNS = {
    "A": [EMPTY, EMPTY, EMPTY, EMPTY, EMPTY],  # stopped at max_steps
    "B": [FOUND,
          ("get_ticket", '{"ticket_id": 176}', "KeyError: 'get_ticket'")],
    "C": [FOUND,
          ("get_issue", '{"issue_id": 176}',
           {"fix": "lease_seconds 900, heartbeat_seconds 30"}),
          ("get_issue", '{"issue_id": 4}',
           {"fix": "a lease longer than the job, ORBIT_LEASE=900"})],
}


def detect_failures(calls: list[tuple]) -> list[str]:
    """Name the failures a trace shows on its face."""
    found = []
    steps_by_call = {}  # (tool, arguments with sorted keys) -> its steps
    for step, (tool, arguments, _output) in enumerate(calls, start=1):
        if tool not in TOOLS:
            found.append(f"wrong tool at step {step}: {tool} isn't offered")
        same = json.dumps(json.loads(arguments), sort_keys=True)
        steps_by_call.setdefault((tool, same), []).append(step)
    for (tool, same), steps in steps_by_call.items():
        if len(steps) >= 3:  # one repeat can be a retry; three is a loop
            found.append(f"loop from step {steps[1]}: {tool}({same}) "
                         f"x{len(steps)}")
    return found


for name, calls in RUNS.items():
    for failure in detect_failures(calls) or ["nothing found"]:
        print(f"run {name}: {failure}")
```

```text
run A: loop from step 2: search_issues({"query": "video transcode"}) x5
run B: wrong tool at step 2: get_ticket isn't offered
run C: nothing found
```

The detector names Run A's first wrong step and Run B's missing tool. Run C's calls are all fine, yet its answer is wrong. The detector reads only the calls, and lost context lives in the model's inputs. To catch it, check the input of the call that answered: is #176's fix still there?

## Quick check

```toy quiz
{"questions": [
  {"q": "An agent stops at max_steps after calling search_issues with the same query five times, and each call returned an empty result. What's the best first fix?",
   "options": ["Raise max_steps to 10", "Make the empty result say what to try next", "Switch to a larger model"],
   "answer": 1, "why": "The cause is the empty result: it gives the model nothing to change. More steps only pay for more repeats."},
  {"q": "An agent fetched the right past issue at step 2, yet its final answer gives another issue's fix. A loop detector finds nothing. What do you check first?",
   "options": ["Whether that issue's result was still in the last model call's input", "Whether the tool's arguments had sorted keys", "Whether the run hit max_steps"],
   "answer": 0, "why": "This is lost context: clearing or compaction can drop evidence after it was fetched. Counting calls can't see it; the model's inputs can."},
  {"q": "You change a prompt to fix an agent bug, and one rerun of the minimal repro passes. What's the right next step?",
   "options": ["Ship it: the repro passed", "Rerun the repro several times and compare the failure rate with the old prompt's", "Add two more fixes to be safe"],
   "answer": 1, "why": "The same input can give a different run, so one pass proves little. Count failures over several tries, before and after."}
]}
```

## Next

Debugging fixes one run you already know is broken; [Day 59: Evaluating Agents](../Day_059_evaluating_agents/evaluating_agents.md) scores the path and the answer over many runs, to find the broken ones.
