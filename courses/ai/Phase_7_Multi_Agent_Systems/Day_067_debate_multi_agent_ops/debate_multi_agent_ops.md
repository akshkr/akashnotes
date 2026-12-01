# Debate, Consensus & Multi-Agent Operations

Issue #109's severity is a judgment call, and one model call can get it wrong. A timed-out flow step showed `running` for five hours, silent to alerts; the maintainer marked it S2, but a model that spots the workaround says S3. Three agents can outvote one bad guess, at three times the bill, and only if you measure that they do.

## The big picture

```mermaid
flowchart TD
    I["Issue #109: S2 or S3?"] --> A["Agent A: harm lens"]
    I --> B["Agent B: workaround lens"]
    I --> C["Agent C: maintainer lens"]
    A -->|"vote + reason"| R{"Consensus rule"}
    B -->|"vote + reason"| R
    C -->|"vote + reason"| R
    R -->|"a clear majority"| L["Label: S2"]
    R -->|"votes split"| D["Next round: each reads the others' reasons"]
    D --> R
```

In **voting**, several agents answer alone and the majority wins. **Debate** adds rounds: each agent reads the others' answers and reasons, then keeps or changes its vote. A **consensus rule** turns the last round into one answer, by majority or by a judge model. Both multiply the bill, so they earn their place only when an eval shows a gain ([Day 59](../../Phase_6_Agents/Day_059_evaluating_agents/evaluating_agents.md)), and only with a cap on each agent's spend.

> **Coming from Software Engineering?** Voting is a quorum read, a read that needs most replicas to agree. It helps only when replicas fail independently: three copies of one corrupt disk agree, and all three are wrong.

## How it works

### 1. Vote by hand

Three agents rate #109 against the [Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md) rubric: S1 outage, S2 major breakage, S3 has a workaround, S4 cosmetic. Each gets a different lens, a line in its instructions that says what to weigh (illustrative votes):

| Agent | Lens | Vote | Reason |
|---|---|---|---|
| A | harm to users | S2 | The failure was silent to alerting |
| B | workaround | S3 | The job reached the DLQ, so it can be replayed |
| C | what maintainers see | S2 | A failed run reports `running` |

Two of three say S2, so the majority is S2, the maintainer's label. Say each agent is right 70% of the time, and their mistakes are independent. Then a majority of three is right 78% of the time: all three right is 0.7 × 0.7 × 0.7 = 0.343, and exactly two right is 3 × 0.7 × 0.7 × 0.3 = 0.441, since any one of the three can be the wrong one. Three copies of one prompt tend to make the same mistakes together, so they stay near 70%, for triple the bill.

Different lenses make the mistakes less alike, though one model still shares its blind spots. A three-way split (S2, S3, S4) has no majority; treat it as no answer, and send it to a debate round or a person.

### 2. Debaters, rounds and a judge

```mermaid
sequenceDiagram
    participant A as Agent A
    participant B as Agent B
    participant C as Agent C
    participant K as Your code
    Note over A,C: Round 1: each answers alone
    A->>K: S2, alerts missed it
    B->>K: S3, the job reached the DLQ
    C->>K: S2, a failed run says running
    Note over A,C: Round 2: each reads the others' reasons, names hidden
    A->>K: S2, kept
    B->>K: S2, nobody would see the next failure
    C->>K: S2, kept
    K->>K: majority S2, 3 of 3
```

Agent B changed its vote: a **flip**. A flip from wrong to right is the point of debating; a flip from right to wrong is the price, since models tend to follow confident peers. Count both in your eval. If they come out about even, round 2 is a paid coin toss.

A judge is one more model call that reads the final arguments and picks a side. A judge can favour one position whatever the content, called position bias ([Day 46](../../Phase_5_Evaluation_and_Observability/Day_046_judge_validation/judge_validation.md)), so run it twice with the order swapped and keep the verdict only if both agree. Three agents, two rounds and two judge calls make 8 calls, against 3 for a vote and 1 for a single call.

### 3. Budgets and spans for many agents

Each agent gets its own dollar cap, inside the run's total. Before each call, your code **reserves** that call's worst case, the most it could cost; after the call, it charges the real cost. Say round 2 had split, so round 3 starts. One call's worst case is $0.0010: 2,000 tokens in at $0.10 per 1M, plus a 1,600-token output cap at $0.50 per 1M. The per-agent cap is $0.002 (illustrative spend):

| Agent | Spent after round 2 | Round 3's worst case | Against the $0.002 cap |
|---|---|---|---|
| A | $0.0008 | $0.0010 | fits: reserve, call, charge |
| B | $0.0014 (long reasons) | $0.0010 | **refused before the call** |
| C | $0.0008 | $0.0010 | fits |

B's round-2 vote stands, and the run returns the best answer so far, labelled partial, as on [Day 48](../../Phase_6_Agents/Day_048_first_agent/first_agent.md).

> **Watch out:** A shared budget checked after each call fails when agents run in parallel: all three pass the check at once, then all three spend. Reserve the worst case before you launch each call.

To see who spent what, record one span per agent per round ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)). Name it `invoke_agent agent_b` and tag it with the OpenTelemetry GenAI names `gen_ai.operation.name` and `gen_ai.agent.name`, plus the round, tokens and dollars. These names are still marked Development, so keep them in one helper.

## When to use it

| Situation | Do this |
|---|---|
| A checkable label (a severity, a duplicate id), and agents with different lenses or evidence | Vote three ways; debate only when the votes split |
| The same model, prompt and evidence for every agent | One call with more reasoning effort ([Day 11](../../Phase_2_Building_with_LLM_APIs/Day_011_reasoning_cot/reasoning_cot.md)) |
| Open-ended writing with no right answer | Skip it; use [Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md)'s evaluator–optimizer |
| A chat reply someone is waiting for | One call: every round adds another model call's wait |

Test it as Day 59 does: one call, a vote and a debate on the same cases. Give the single call more reasoning effort, so all three cost about the same. On 20 cases, a gain of one or two is noise.

## The code

```python
# script_id: day_067_debate_multi_agent_ops/vote_severity
# run: needs key · uv add "openai>=3.46,<4" pydantic
import os
from collections import Counter
from typing import Literal
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
PRICE = {"input": 0.10, "output": 0.50}  # $ per 1M tokens, gpt-6-luna

# stand-in: issue #109 typed in, shortened; issues.jsonl has it in full
ISSUE = """# `orbit flows status` shows step as running forever after ORB-1502
A step in our nightly flow timed out on all three attempts and went
to the DLQ, which is fine, but the run never moved to a failed state.
Five hours later `orbit flows status` still shows the step running.
Our alerting checks for failed runs, so this one was silent."""
RUBRIC = ("Rate this Orbit bug's severity. S1 outage, S2 major breakage, "
          "S3 has a workaround, S4 cosmetic. ")
LENSES = {"agent_a": "Weigh the harm to the people running it.",
          "agent_b": "Weigh whether a workaround exists.",
          "agent_c": "Weigh what the maintainers can see."}

class Vote(BaseModel):
    severity: Literal["S1", "S2", "S3", "S4"]
    reason: str

def majority(votes: list[str]) -> str | None:
    top = Counter(votes).most_common(1)  # [(label, count)], or [] if no votes
    if top and top[0][1] > len(votes) / 2:
        return top[0][0]
    return None  # a split: no majority

def cost_from_usage(usage) -> float:  # stand-in: Day 12's, without caching
    return (usage.input_tokens * PRICE["input"]
            + usage.output_tokens * PRICE["output"]) / 1_000_000

client = OpenAI()
votes = []
total_tokens = 0
total_dollars = 0.0  # tokens and dollars across all agents
for agent, lens in LENSES.items():
    resp = client.responses.parse(
        model=MODEL, instructions=RUBRIC + lens, input=ISSUE,
        text_format=Vote, reasoning={"effort": "low"},
        max_output_tokens=1_600)  # step 3's per-call output cap
    dollars = cost_from_usage(resp.usage)
    total_tokens += resp.usage.total_tokens
    total_dollars += dollars
    vote = resp.output_parsed  # None: refusal, or stopped before JSON (Day 16)
    if vote is None:
        print(f"{agent}: no vote ({resp.status})")
        continue
    votes.append(vote.severity)
    print(f"{agent}: {vote.severity}, ${dollars:.5f}, {vote.reason}")

print("votes:", votes, "-> majority:", majority(votes) or "none, escalate")
print(f"{total_tokens} tokens, ${total_dollars:.5f} for {len(LENSES)} agents")
```

```text
Output pending: filled from a recorded run.
```

What to look for: three votes, each with its own cost, then the majority. If the votes split three ways, the last line but one says `none, escalate`.

Cost: well under $0.01 on gpt-6-luna for the three calls (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "Three agents share one prompt and agree on almost every issue, yet their majority is no more accurate than one call. What is the likely cause?",
   "options": ["Their mistakes are correlated, so they fail together", "Majority voting needs at least five agents", "The agents need a higher temperature"],
   "answer": 0, "why": "Copies of one prompt make the same mistakes on the same items. Different lenses or evidence make the mistakes less alike, so a majority can gain."},
  {"q": "In a debate's second round, about as many agents switch from right to wrong as from wrong to right. What does that tell you?",
   "options": ["Add a third round", "The second round costs calls but adds no accuracy", "The judge has position bias"],
   "answer": 1, "why": "Good and bad flips cancel out, so round 2 is a paid coin toss. Drop it, or give agents different evidence."},
  {"q": "Three parallel agents each check a shared dollar budget after their call returns, and the run overspends. What fixes it?",
   "options": ["Check the budget twice after each call", "Run the agents one at a time with no budget", "Reserve each call's worst-case cost before launching it"],
   "answer": 2, "why": "All three pass a check-after at the same moment. A reservation holds the money before the call starts."}
]}
```

<details><summary>Go deeper: agents owned by other teams (A2A)</summary>

Sometimes the other agent belongs to another team or vendor, and you can't import its code.

**A2A** (the Agent2Agent protocol) is an open protocol for that case. Google contributed it, and it now sits under the Linux Foundation. An agent publishes an **agent card** that says what it can do; other agents send it **tasks** and exchange **messages** with it. The remote agent stays a black box.

A2A complements MCP rather than replacing it:

| Protocol | Connects | Course days |
|---|---|---|
| MCP | an agent to tools and data | [Day 39](../../Phase_4_Tools_and_MCP/Day_039_mcp_clients/mcp_clients.md), Day 40 |
| A2A | an agent to another team's agent | not built in this course |

The spec was at v1.0.1 and the Python package `a2a-sdk` at 1.3.0 as of 2026-11 (verify both before you build on them). The course writes no A2A code. The [A2A spec repository](https://github.com/a2aproject/A2A) has the transports, auth and task details for when a partner integration needs them.

</details>

## Next

More agents mean more places where untrusted text can steer a model; [Day 68: Threat Modeling LLM Applications](../../Phase_8_Safety_and_Security/Day_068_threat_modeling/threat_modeling.md) maps where those attacks get in.
