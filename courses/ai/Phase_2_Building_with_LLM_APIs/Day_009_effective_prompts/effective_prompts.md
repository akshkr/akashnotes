# Writing Effective Prompts

Orbit issue #15 reports that `ORB-1201` errors in Orbit 2.8.0 name positional arguments by index (`argument 0`), not by name. Send it to a model under "Summarize this issue." and you get a summary, but not one anybody asked for.

## The big picture

```mermaid
flowchart TD
    G["Goal: what to do"] --> P["The prompt"]
    A["Audience: who reads the reply"] --> P
    C["Constraints: rules you can check"] --> P
    F["Format: the reply's exact shape"] --> P
    D["The issue, inside tags"] --> P
    P --> M["Model"]
    M -->|"nothing left to guess"| O["A reply you can check"]
```

Write a prompt as a **brief**: what you'd tell a smart colleague on their first day, who knows a lot but nothing about your task. It has four parts, each in its own marked section. The data sits apart, inside **tags** (markers like `<issue>…</issue>` that show where a piece of text starts and ends).

> **Coming from Software Engineering?** A prompt is a ticket for a contractor who has never seen your codebase and never asks a question. "Fix the login thing" gets you something; a ticket with acceptance criteria gets you what you meant.

## How it works

### 1. The vague prompt fails

```text
instructions:  Summarize this issue.
input:         <issue>
               SerializationError says `argument 0` for positional arguments
               2.8.0's ORB-1201 messages now name the argument, which is great,
               but only for keyword arguments. For positional ones you get …
               </issue>
```

This leaves four questions open: how long, for whom, which details must stay, and in what shape. A model writes the likeliest continuation of its input ([Day 3](../../Phase_1_How_LLMs_Work/Day_003_what_is_an_llm/what_is_an_llm.md)), so it answers each one with the typical choice. When you run the code below, look for a paragraph instead of a list, a missing `ORB-1201` or `2.8.0`, or an `orbit` command the issue never mentions.

### 2. Rewrite it by hand: the four parts

| Part | The question it answers | For issue #15 |
|---|---|---|
| Goal | What's the task? | Summarize this Orbit GitHub issue. |
| Audience | Who reads it, and how long do they have? | The on-call maintainer, who decides in a minute whether to act. |
| Constraints | What must be true of the answer? | 3 bullets of 20 words or fewer; error codes copied exactly; the version, or "version: unknown"; an `orbit` command only if the issue names it. |
| Format | What exact shape comes back? | Only the bullets, each starting with `- `. |

Write each constraint so a few lines of code could test it: you can count "exactly 3 bullets", but not "be concise". And give the model an honest way out. Once "version: unknown" is allowed, a made-up version is no longer the likeliest answer.

> **Watch out:** Magic phrases ("you are the world's best engineer", threats, promised tips, VERY IMPORTANT in capitals) tell the model nothing about your task. Spend those words on the goal, audience, constraints and format.

### 3. Mark the sections with tags

```text
instructions:  <goal>Summarize this Orbit GitHub issue.</goal>
               <audience>The on-call maintainer, deciding in a minute.</audience>
               <rules>
               - Write exactly 3 bullets, each 20 words or fewer.
               - Copy every error code (like ORB-1001) exactly as written.
               - Give the Orbit version, or write "version: unknown".
               - Name an orbit command only if it appears inside <issue>.
               </rules>
               <format>Return only the 3 bullets, each starting with "- ".</format>
input:         <issue> SerializationError says `argument 0` … </issue>
```

Tags show the model, and the next person to edit the prompt, where each part begins and ends. The brief goes in `instructions` and the issue in `input`, the two slots from [Day 8](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md). Tags mark a boundary but don't stop a hostile issue from giving orders; [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) covers that.

### 4. Turn it into a template

```mermaid
flowchart LR
    T["Template: text with $title, $body"] --> S{"substitute()"}
    V["Values from issue #15"] --> S
    S -->|"every slot filled"| P["The prompt to send"]
    S -->|"a slot missing"| K["KeyError, before any call"]
```

The brief stays the same for all 240 Orbit issues; only the issue changes, so it goes in a **template**: prompt text with named slots, filled in at call time. Python's `string.Template` fills `$name` slots and leaves the braces of a JSON example alone, which `str.format` doesn't. Use `substitute()`: `safe_substitute()` would quietly send the literal text `$body` to the model.

### 5. One job per prompt

```mermaid
flowchart TD
    I["Issue #15"] --> O["One prompt: summarize, label and reply"]
    O --> B["One blob: which part failed?"]
    I --> S["Prompt 1: summarize"]
    S -->|"3 bullets"| L["Prompt 2: label it"]
    S -.->|"check bullets and codes"| C1["pass or fail"]
    L -.->|"check the label is allowed"| C2["pass or fail"]
```

A prompt that does three jobs returns one answer you can't test piece by piece. Split it, and each prompt gets its own format and its own check. [Day 41](../../Phase_4_Tools_and_MCP/Day_041_workflow_patterns/workflow_patterns.md) chains calls like these.

## The code

```python
# script_id: day_009_effective_prompts/vague_vs_brief
# run: needs key · uv add "openai>=3.46,<4"
import json
import os
from pathlib import Path
from string import Template

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))

VAGUE = "Summarize this issue."
BRIEF = """\
<goal>Summarize this Orbit GitHub issue.</goal>
<audience>The on-call maintainer, deciding in a minute.</audience>
<rules>
- Write exactly 3 bullets, each 20 words or fewer.
- Copy every error code (like ORB-1001) exactly as written.
- Give the Orbit version, or write "version: unknown".
- Name an orbit command only if it appears inside <issue>.
</rules>
<format>Return only the 3 bullets, each starting with "- ".</format>"""
ISSUE = Template("<issue>\n$title\n\n$body\n</issue>")


def load_issue(issue_id: int) -> dict:
    path = DATA_DIR / "issues" / "issues.jsonl"
    with open(path, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["id"] == issue_id:
                return row
    raise KeyError(issue_id)


def ask(client: OpenAI, brief: str, issue: dict) -> str:
    resp = client.responses.create(
        model=MODEL,
        instructions=brief,
        input=ISSUE.substitute(title=issue["title"], body=issue["body"]),
        reasoning={"effort": "low"},
    )
    return resp.output_text


client = OpenAI()
issue = load_issue(15)  # ORB-1201 on Orbit 2.8.0
for name, brief in [("VAGUE", VAGUE), ("BRIEF", BRIEF)]:
    print(f"--- {name} ---")
    print(ask(client, brief, issue))
```

```text
Output pending: filled from a recorded run.
```

Only the brief changes between the two calls: the model, the effort ([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md)) and the issue stay the same. Check the vague answer against step 1's list, then check that the brief's answer is three bullets keeping `ORB-1201` and `2.8.0`. Two answers on one issue are a hint, not proof; [Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md) scores a rewrite across many cases.

Cost: well under $0.01 on gpt-6-luna, about 650 tokens in at $0.10 per 1M and under 1,000 out at $0.50 per 1M (illustrative; prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A prompt says only \"Summarize this issue.\" and the summaries keep dropping the error code the team searches for. What's the best fix?",
   "options": ["Switch to a bigger model", "Add \"VERY IMPORTANT: be accurate\" at the top", "Add a rule: copy every error code exactly as written"],
   "answer": 2, "why": "The model drops what the prompt never asked it to keep. A specific, checkable rule fixes that; shouting adds no information."},
  {"q": "A prompt template (Python's string.Template) fills $body with safe_substitute(), and one call sends the literal text \"$body\" to the model. What would have caught it?",
   "options": ["substitute(), which raises KeyError when a slot has no value", "Wrapping $body in <issue> tags", "Putting the template in instructions instead of input"],
   "answer": 0, "why": "substitute() fails before any call is made; safe_substitute() leaves the slot as it was and sends it."},
  {"q": "One prompt asks a model to summarize an issue, label it and draft a reply. When the output is wrong, nobody can tell which part failed. What helps most?",
   "options": ["Raise the reasoning effort", "Split it into focused prompts, each with its own format and check", "Add more background about the project"],
   "answer": 1, "why": "One job per prompt gives each output a shape you can test on its own."}
]}
```

<details><summary>Go deeper: why vague prompts invent things</summary>

A model writes text by picking a likely next token, again and again, given everything before it. Where the prompt says nothing, "likely" means typical for text that looks like this. Typical summaries are paragraphs. Typical troubleshooting advice for a command-line tool names a retry command, whether or not the tool has one.

So the most useful rules fill a gap with something true or checkable. "Write 'version: unknown'" gives the model a likely-looking answer that is also true. "Name an orbit command only if it appears inside `<issue>`" shrinks the set of commands to ones you can verify. When a reply invents a detail, ask: did my prompt leave a gap that a confident guess fills more naturally than an honest blank?

Reasoning models change how much you spell out, not whether you need a brief. OpenAI's [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning) advises a clear goal, firm constraints and an explicit output format, without prescribing every intermediate step. [Day 11](../../Phase_2_Building_with_LLM_APIs/Day_011_reasoning_cot/reasoning_cot.md) tests when asking for step-by-step working still helps.

</details>

## Next

A brief describes what you want, but some formats and labels are easier to show than to describe; [Day 10: Few-Shot Prompting](../../Phase_2_Building_with_LLM_APIs/Day_010_few_shot_prompting/few_shot_prompting.md) adds worked examples to the prompt.
