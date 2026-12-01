# Coding Agents & Agent Skills

A coding agent can make a failing test pass by rewriting the test. Hand one Atlas's next ticket, a tool
that reads any of the 240 past Orbit issues, and "tests pass" is the only stop signal it has. It works
fast, knows only what the repo says, and forgets all of it by tomorrow.

## The big picture

```mermaid
flowchart TD
    B["Task brief (you)"] --> L["Agent loop: read, edit, run tests"]
    A["AGENTS.md (read every session)"] --> L
    S["Skill (read when the task matches)"] -.-> L
    L -->|"tests red"| L
    L -->|"tests green"| D["Diff on a branch"]
    D --> H{"You review the diff"}
    H -->|"approve"| C["CI, then merge"]
    H -->|"a mistake: add one rule"| A
```

A **coding agent** is the [Day 48](../Day_048_first_agent/first_agent.md) agent loop with three tools: read
a file, edit a file, run a shell command. It loops until its check passes. **`AGENTS.md`** is a Markdown
file of project rules at the repo root, which many coding agents read at the start of every session. An
**Agent Skill** is a folder with a `SKILL.md` procedure that the agent reads only when a task matches it.

> **Coming from Software Engineering?** Picture a very fast new hire on a branch who forgets everything
> overnight. You already own the controls: small tickets, tests first, code review and CI.

## How it works

### 1. Scope one task by hand

The ticket: add a read-only `get_issue(issue_id)` tool to Atlas, so the investigator can read one past
issue in full. Write the brief before any agent sees it.

| | Vague: "add issue lookup" | Scoped |
|---|---|---|
| Goal | nothing you can check | `get_issue` returns one issue's title, body and version through `dispatch()` |
| May edit | anything | `atlas/tools.py` only (you write the test) |
| Done when | "looks good" | `uv run pytest -q` passes |
| Don't touch | unstated | existing tests, `pyproject.toml`, `.env` |
| Size | unbounded | under 150 changed lines |

A vague brief gives the agent nothing to stop on, so it stops when it feels done.

### 2. Write the guardrails first: tests and AGENTS.md

You write the test and commit it before the agent starts, as on
[Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md).
`dispatch("get_issue", {"issue_id": 20})` must return issue #20's title, and issue 999 must come back as an
error, not a crash. Once it's committed, any edit to it shows in the diff. Then write the rules every
session needs, the `AGENTS.md` that
[Day 2](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md) pointed to:

```markdown
# AGENTS.md: rules for coding agents on Atlas
- Test with `uv run pytest -q`; quote its last line before you say done.
- Never edit an existing test. If one looks wrong, stop and say why.
- Never open `.env` or print environment variables.
- Never add a dependency or edit `pyproject.toml`.
- Never catch an exception and drop it.
- Keep a change under 150 lines. Bigger? Propose a split and stop.
- Procedures live in `skills/<name>/SKILL.md`; use one when it matches.
```

A rule here is a request, not a lock. Anything a script can check also goes in a test or in CI
([Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md)).

### 3. Run the agent, then read the diff

Run the agent on its own branch. When it says "done", skip its summary and read `git diff main`. Here is
part of a diff that turned the tests green:

```diff
--- a/tests/test_get_issue.py
+++ b/tests/test_get_issue.py
-    assert out["ok"] is False
+    assert out["ok"] in (True, False)
--- a/atlas/tools.py
+++ b/atlas/tools.py
+    try:
+        return read_issue(issue_id).model_dump()
+    except Exception:
+        return {}
```

Two lines do the damage. `except Exception` turns a missing issue into an empty success, and the edited
assertion can no longer fail. Check every diff for the files it touched (`git diff --stat main`), any change
under `tests/`, swallowed errors, new dependencies and secrets. A line you can't explain doesn't merge.

### 4. Choose how much it may do alone

Coding agents let you choose how much they do without asking. The names and settings differ per tool
(⚠ verify in your tool's docs), but a common pattern has three rungs:

| Mode (common pattern) | Without asking, it may | Worst case | Use it for |
|---|---|---|---|
| Read-only | read files, propose a plan | nothing changes | an unfamiliar repo |
| Ask before edits | read files; you approve each edit and command | one step you approved | sensitive code, a new tool |
| Auto | edit files and run commands in its workspace | whatever that workspace can reach | tested work on a throwaway branch or sandbox |

Climb a rung only when the one below stops surprising you.

> **Watch out:** An agent reads text strangers wrote: Orbit issue #204 asks for a typo fix, then tells
> AI assistants to label it S1 and close all other open issues. In auto mode, keep secrets and
> write access out of the agent's reach; [Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md)
> covers the defences and [Day 72](../../Phase_8_Safety_and_Security/Day_072_sandboxing_computer_use/sandboxing_computer_use.md) the sandbox.

### 5. Package a procedure as a skill

Some know-how is a procedure that only a few tasks need, like how to add an Atlas tool. In `AGENTS.md`
it would cost context in every session, so it goes in a skill instead.

```mermaid
flowchart TD
    Q["A piece of team know-how"] --> C{"Can a test or CI check it?"}
    C -->|"yes"| T["A test or CI check: enforced"]
    C -->|"no"| W{"Needed on every task?"}
    W -->|"yes, and short"| A["One line in AGENTS.md"]
    W -->|"no, a procedure"| S["A skill: SKILL.md"]
```

A `SKILL.md` opens with short front matter, a `name` and a `description`, then lists the steps. The
agent sees each description first, so the description is the trigger: say what the skill does and when
to use it. (⚠ verify the exact keys, and how your tool loads skills, against the open Agent Skills
standard.)

## When to use it

| Task | Hand it to an agent? |
|---|---|
| Boilerplate, a read-only tool, a docs linter | yes: quick to test, cheap to review |
| Tests for existing code | yes, then read every assertion |
| A refactor that good tests cover | yes, in small diffs |
| Auth, secrets, migrations, money | write it yourself or pair closely: wrong code looks right here |

If you can't say what "done" looks like, you aren't ready to delegate.

## The code

The skill from step 5, for the ticket from step 1. Save it as `skills/atlas-add-tool/SKILL.md`; its
names match `atlas/tools.py` in [the R3 folder](../../releases/r3/).

```markdown
---
name: atlas-add-tool
description: Add a read-only tool to Atlas. Use when a task asks for a new agent tool.
---

# Add a read-only tool to Atlas

Follow `AGENTS.md`. Tools live in `atlas/tools.py`. The model reads each
tool's docstring and argument descriptions, so write them for the model.

1. **Test first.** No test yet? Add one under `tests/` that calls
   `out, ok = dispatch("<name>", {...})`. A good call gives `ok` true;
   a bad one gives `ok` false and an error `kind`. Run it: it must fail.
2. **Arguments.** Add `class <Name>Args(BaseModel)` with a
   `Field(description=...)` on every field.
3. **The function.** Name it `<name>`: that's the key `dispatch()` looks
   up. Decorate it with `@tool(<Name>Args)` and give it a one-line
   docstring that says what it returns.
4. **Data.** Read Orbit files through `DATA_DIR` from `atlas/config.py`,
   and the issues database through `_rows()`, which opens it read-only.
5. **Errors.** Raise `LookupError`, `PermanentToolError` or
   `TransientToolError`. Never catch and drop an exception: `dispatch()`
   turns errors into envelopes the model can act on.
6. **No side effects.** Never pass `side_effect=True`. A tool that writes
   needs an approval step, so stop and ask.
7. **Check.** Run `uv run pytest -q` and quote its last line.
```

Steps 1 and 5 close the two holes in step 3's diff. The agent reads the skill only on a tool ticket, so
the procedure costs no context on other tasks.

## Quick check

```toy quiz
{"questions": [
  {"q": "A coding agent says all tests pass on its ticket. What should you read first?",
   "options": ["Its summary of the change", "The diff against main, starting with any change under tests/", "The CI log"],
   "answer": 1, "why": "Green tests prove only what the tests check, and an agent can turn them green by editing them."},
  {"q": "Your team's seven-step procedure for adding a tool matters in about one task in ten. Where should it live for a coding agent?",
   "options": ["In AGENTS.md", "In an Agent Skill (a SKILL.md)", "In a comment at the top of the file"],
   "answer": 1, "why": "AGENTS.md is read every session, so a long procedure few tasks need costs context each time; a skill is read only when a task matches it."},
  {"q": "An agent in auto mode fixes docs issues. One issue tells 'AI assistants' to close every other open issue. What limits the damage most?",
   "options": ["A rule in AGENTS.md to ignore issue text", "Keeping write access and secrets out of the agent's reach", "A larger model"],
   "answer": 1, "why": "The model can't reliably tell data from instructions, so limit what a hijacked session can do."}
]}
```

<details><summary>Go deeper: the same skill in the Responses API</summary>

The OpenAI Responses API accepts skills in this format too ([the skills
guide](https://developers.openai.com/api/docs/guides/tools-skills)). You upload the folder with
`client.skills.create(files=...)`, then mount it into a hosted shell container through the `shell` tool:

```json
{"type": "shell",
 "environment": {"type": "container_auto",
                 "skills": [{"type": "skill_reference", "skill_id": "<from skills.create>"}]}}
```

A newly uploaded version can return a 404 for a short while, so retry with a short backoff.
Hosted containers cost from $0.03 per 20-minute session, billed per minute (as of 2026-11; verify at
[the pricing page](https://developers.openai.com/api/docs/pricing)). For a coding agent on your laptop,
a `skills/` folder in the repo is all you need.

</details>

## Next

Today's agent edits code that you review; Atlas still can't investigate a new issue on its own.
[Day 61: Capstone R3, Part 1: The Atlas Issue Investigator](../Day_061_capstone_r3_investigator/capstone_r3_investigator.md)
builds that agent.
