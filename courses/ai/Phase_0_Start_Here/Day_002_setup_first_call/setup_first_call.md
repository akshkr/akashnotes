# Setup & Your First LLM Call

Over 100 days, Atlas sends Orbit's 45 docs and 240 issues to a model thousands of times. Every call spends
money, unlocked by one secret key. A key pushed to GitHub, or an account with no spend limit, can cost more
than the whole course.

## The big picture

```mermaid
flowchart LR
    E[".env file (your key)"] -->|"loaded at run time"| P["Your script"]
    P -->|"SDK sends an HTTPS request"| A["OpenAI API"]
    A -->|"text + usage"| P
    P -->|"usage × price"| D["Cost in dollars"]
    E --x|"never committed"| G["Git and GitHub"]
```

An **API key** is a secret string that lets whoever holds it spend your account's money. The **SDK** (the
official Python library for the API) turns one method call into an HTTPS request. The reply carries the text
and its **usage**: the tokens you sent and got back, which is what you pay for. The crossed edge is the rule
for the whole course: the key reaches your program, never git.

> **Coming from Software Engineering?** The SDK is a typed REST client, like Stripe's: build a client, call a
> method, get a typed object back. `usage` is the meter on every call.

## How it works

### 1. Make a uv project and get the Orbit data

Install **uv** first, with the [setup primer](../../Appendix_Primers/A02_project_setup_secrets.md). It
installs Python packages per project and pins their exact versions in `uv.lock`, so code that runs today still
runs next month. [The Orbit data](../../datasets/orbit/) lives in the course repo: clone it once, next to your
project.

```bash
uv init atlas --python 3.11      # a project folder with its own git repo
cd atlas
uv add "openai>=3.46,<4" python-dotenv
git clone https://github.com/akshkr/akashnotes.git ../akashnotes
ls ../akashnotes/courses/ai/datasets/orbit     # docs  eval  issues …
```

### 2. Keep the key in `.env`, behind a spend limit

An **environment variable** is a named setting the operating system hands your program. The key lives in a
`.env` file that git ignores, and `python-dotenv` copies it into the environment when the script starts.
`ATLAS_MODEL` names the model every script calls, and `ORBIT_DATA` holds the Orbit folder's full path
(`pwd` inside that folder prints it).

```text
# .env  (on your machine only; never commit it)
OPENAI_API_KEY=sk-...paste your key here...
ATLAS_MODEL=gpt-6-luna
ORBIT_DATA=/full/path/to/akashnotes/courses/ai/datasets/orbit
```

Run `echo ".env" >> .gitignore`, then `git check-ignore .env`: it prints `.env` only when git will skip the
file. Before the first call, add a little prepaid credit and set a monthly spend limit, as the
[setup primer](../../Appendix_Primers/A02_project_setup_secrets.md) shows. The syllabus's per-day estimates
add up to about $13–17 for all 100 days, plus up to $5 of hosting, so a $25 limit leaves room for reruns.

> **Watch out:** If a key ever reaches GitHub, revoke it in the dashboard and make a new one. Deleting the
> commit isn't enough, because scanners and forks may already have a copy.

Many coding assistants read an `AGENTS.md` file at the project root for rules like "never open `.env`";
[Day 60](../../Phase_6_Agents/Day_060_coding_agents_skills/coding_agents_skills.md) writes one.

### 3. Make the first call

A call is `client.responses.create(model=..., input=...)`. The SDK sends it with your key, and the reply's
`output_text` holds the text. Without a key, `OpenAI()` fails at once with `OpenAIError: Missing credentials`.
Other failures are [HTTP errors](../../Appendix_Primers/A05_http_json_apis.md#status-codes-that-matter) from
the server, and each points to one fix:

| You see | Cause | Fix |
|---|---|---|
| `AuthenticationError` (401) | The key is wrong, revoked or mistyped | Paste a fresh key into `.env` |
| A billing error about credit | The account has no credit left | Add credit; retrying won't help |
| An error saying the model doesn't exist | A typo in the model ID, or no access to it | Fix `ATLAS_MODEL` in `.env` |

### 4. Read the usage, then the dollars

`usage` counts **tokens**, the word-pieces a model reads and bills by
([Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md)). Prices are per million tokens, and output
costs more. `gpt-6-luna` can also think before it answers: those hidden reasoning tokens count inside
`output_tokens` and bill at the output rate. Here's one small call (the token counts are illustrative):

| | Tokens | Price per 1M | Cost |
|---|---|---|---|
| Input | 20 | $0.10 | 20 × 0.10 / 1,000,000 = $0.000002 |
| Output, reasoning included | 150 | $0.50 | 150 × 0.50 / 1,000,000 = $0.000075 |
| **One call** | | | **$0.000077** |

That's under a hundredth of a cent, but 10,000 calls a day is about $0.77 a day. Prices are for
`gpt-6-luna` as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing).

## The code

```python
# script_id: day_002_setup_first_call/hello_llm
# run: needs key · uv add "openai>=3.46,<4" python-dotenv
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # copies .env into the environment; real variables win
MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
# gpt-6-luna, USD per 1M tokens (as of 2026-11; verify)
PRICE_PER_1M = {"input": 0.10, "output": 0.50}

print("Orbit data found:", (DATA_DIR / "docs").is_dir())

client = OpenAI()  # reads OPENAI_API_KEY from the environment
resp = client.responses.create(
    model=MODEL,
    input="In one sentence, what does a background job queue do?",
)
print(resp.output_text)

u = resp.usage
reasoning = u.output_tokens_details.reasoning_tokens
cost = (u.input_tokens * PRICE_PER_1M["input"]
        + u.output_tokens * PRICE_PER_1M["output"]) / 1_000_000
print(f"input tokens:  {u.input_tokens}")
print(f"output tokens: {u.output_tokens} ({reasoning} of them reasoning)")
print(f"cost: ${cost:.6f}, about ${cost * 10_000:.2f} for 10,000 calls")
```

```text
Output pending: filled from a recorded run.
```

Save it as `hello_llm.py` in `atlas/` and run `uv run hello_llm.py`. Look for `Orbit data found: True`, one
sentence of text, then the receipt: token counts and a cost far below a cent. Run it twice and the text and the
output count change; [Day 3](../../Phase_1_How_LLMs_Work/Day_003_what_is_an_llm/what_is_an_llm.md) explains why.

Cost: well under $0.01 on gpt-6-luna (prices as of 2026-11; verify at the
[pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "Your first call to the OpenAI API fails with a billing error: the account has no credit left. What should you do?",
   "options": ["Retry in a loop until it goes through", "Add credit to the account; retrying won't help", "Create a new API key"],
   "answer": 1, "why": "The key and the code are fine. Until the account has credit, every retry fails the same way."},
  {"q": "Before your first commit, `git status` lists `.env`, the file holding your API key, under \"Untracked files\". What's wrong?",
   "options": ["Nothing: commit it with the code", "The key inside is invalid", "`.env` isn't in `.gitignore`, so the key would be committed"],
   "answer": 2, "why": "Add `.env` to `.gitignore` before the first commit. A key that was ever pushed must be revoked, because deleting the commit doesn't remove copies."},
  {"q": "A call to gpt-6-luna reports 20 input tokens and 150 output tokens, 96 of them reasoning. How many output tokens do you pay for?",
   "options": ["54: the 150 minus the hidden reasoning", "150: reasoning tokens are already inside the output count", "246: the 150 plus the 96 reasoning tokens"],
   "answer": 1, "why": "Reasoning tokens are counted inside output_tokens and billed at the output rate, even though you never see them."}
]}
```

<details><summary>Go deeper: another provider, or no card yet</summary>

**Anthropic.** The same call through Anthropic's SDK (`uv add anthropic`, with `ANTHROPIC_API_KEY` in `.env`)
has the same parts under different names:

```python
# script_id: day_002_setup_first_call/hello_claude
# fragment
import anthropic

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
msg = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=200,  # required; OpenAI's max_output_tokens is optional
    system="You are a concise assistant.",  # top level, not a message
    messages=[{"role": "user", "content": "What does a job queue do?"}],
)
print("".join(b.text for b in msg.content if b.type == "text"))
print(msg.usage.input_tokens, msg.usage.output_tokens)
```

`content` is a list of blocks, so join the text ones. There's no `temperature` to set, so don't copy sampling
settings across providers. `claude-haiku-5-5` lists at $0.10 in and $0.50 out per 1M tokens, for prompts up
to 100K tokens (as of 2026-11; ⚠ verify on Anthropic's pricing page).
[Day 7](../../Phase_1_How_LLMs_Work/Day_007_choosing_a_model/choosing_a_model.md) compares providers.

**No card yet?** Run a model on your laptop with Ollama, an open-source app for local models, and point the
same OpenAI client at it: `OpenAI(base_url="http://localhost:11434/v1/", api_key="ollama")`, with a local
model name such as `qwen3:4b-instruct-2507-q4_K_M` as `ATLAS_MODEL`. The key is required but ignored. Some
features won't work locally: Ollama keeps no conversation state on the server, for one, and a small model
answers less well. A local server may not report reasoning tokens, so drop the `reasoning` line from the script
if it fails there.
[Day 91](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md) sets it
up properly.

</details>

## Next

You've made a call and priced it, but not what answered it; that's
[Day 3: What an LLM Is (and Isn't)](../../Phase_1_How_LLMs_Work/Day_003_what_is_an_llm/what_is_an_llm.md).
