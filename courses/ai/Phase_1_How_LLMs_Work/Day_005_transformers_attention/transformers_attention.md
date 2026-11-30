# Inside the Transformer: Attention & Context Windows

Orbit's 45 doc pages and 240 issues come to about 144,000 tokens. That fits in `gpt-6-luna`'s
window, so why not paste all of it into every question Atlas answers? Because every token you send costs
time and money, and a model gets worse at finding one fact as the pile grows.

## The big picture

```mermaid
flowchart TB
    P["Your prompt: N tokens"] -->|"each token looks at the ones before it"| A["Attention"]
    A -->|"the work grows faster than N"| L["So long prompts have limits"]
    L --> W["A fixed budget: input + output must fit"]
    L --> T["More time before the first word"]
    L --> M["More money per request"]
    L --> Q["Some accuracy lost"]
```

A **transformer** is the model design behind GPT, Claude and almost every current LLM. Its core step is
**attention**: each token looks back at the tokens before it and pulls in meaning from the ones that matter.
Because every token is compared with every earlier token, the context window from
[Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md) is a hard budget, and each extra token
adds more work than the last.

> **Coming from Software Engineering?** Attention is a fuzzy dictionary lookup. Every key matches a little,
> and you get back a blend of all the values, weighted by how well each key matched.

## How it works

### 1. Attention is a fuzzy lookup

Take one line from an Orbit bug report: "The worker lost its lease because it **ran** too long." When the
model reaches "ran", it must work out what ran. Give a few earlier words a relevance score for "ran", then
divide by the total so the weights add up to 1:

| Earlier word | Score | Weight | Score if the verb is "**expired**" |
|---|---|---|---|
| worker | 6 | 6 / 10 = 0.6 | 1 → 0.1 |
| lease | 3 | 3 / 10 = 0.3 | 8 → 0.8 |
| lost | 1 | 1 / 10 = 0.1 | 1 → 0.1 |

The new meaning of "ran" is a blend: 60% worker, 30% lease. Change the verb and the weights flip, because
workers run and leases expire. The scores here are made up; a real model learns how to produce them.

### 2. The pipeline: tokens to the next token

```mermaid
flowchart TB
    A["Your text"] -->|"Day 4"| B["Tokens"]
    B --> C["Vectors: a list of numbers per token"]
    C --> D["Attention: each token blends in earlier ones"]
    D --> E["Feed-forward: each token refined on its own"]
    E -->|"repeat for many layers"| D
    E --> F["Scores for every possible next token"]
    F -->|"pick one, append, run again"| B
```

A **vector** is a list of numbers that stands for a token's meaning. A layer is one attention step plus
one refining step, and a model stacks dozens of them. "Earlier tokens" means the whole request:
instructions, history, pasted docs and the reply so far. Double the prompt and the attention pairs roughly
quadruple: 8,000 tokens make about 32 million pairs per layer, and 128,000 make about 8 billion.

### 3. The window is a budget: input plus output must fit

```mermaid
flowchart TB
    I["Instructions"] --> S["Request"]
    D["Docs and history"] --> S
    R["Room for the reply, reasoning included"] --> S
    S --> C{"Input at most 922K?"}
    C -->|"yes"| OK["Sent: 128K stays free for the reply"]
    C -->|"no"| E["400 error: nothing is dropped for you"]
    OK -->|"reply hits its limit"| INC["Status incomplete, no error"]
```

`gpt-6-luna` takes up to 1,050,000
tokens per request, at most 922,000 of them input and at most 128,000 output. Those two add up to the
window, so the input cap keeps 128K free for the reply, and the one check you need is on the input. Trace
Atlas pasting everything: 143,693 tokens in is well under 922,000.

Send more input, and by default the API refuses with a 400 error. Its `truncation="auto"` setting drops the
oldest items instead, so a chatbot that "forgets" is an app or a setting trimming history, not the model.
A reply that runs out of room raises no error: the response comes back with status `incomplete`.
Reasoning tokens (Day 6) count as output, so OpenAI suggests leaving at least 25,000 for the reply.

### 4. Long prompts cost time, money and accuracy

| Cost | What happens | Atlas pasting everything |
|---|---|---|
| Time | The model reads the whole prompt before it writes the first word | 144,000 tokens read for a one-paragraph answer |
| Money | Above 272,000 input tokens, the whole request bills at 2× input and 1.5× output | 271,000 tokens in: $0.0271. 273,000: $0.0546 |
| Accuracy | Facts get used less reliably as input grows; near-miss passages make it worse | The one `leases-and-heartbeats.md` page sits among 285 texts |

Servers already soften the time cost: they keep each token's attention notes in a **KV cache**, so each
new output token reuses them instead of re-reading the prompt. The accuracy cost is called **context
rot**; Chroma's [Context Rot toolkit](https://github.com/chroma-core/context-rot) is one way to measure
it. On some models, facts in the middle of a long prompt are used less reliably than facts near the
start or end: **lost in the middle**. Prices are for `gpt-6-luna`, as of 2026-11;
[verify](https://developers.openai.com/api/docs/pricing).

> **Watch out:** Crossing 272,000 input tokens raises no error. One extra document can double the input
> bill of every request, so guard the line in code.

## The code

```python
# script_id: day_005_transformers_attention/budget_check
# run: runs · uv add tiktoken
import json
import os
from pathlib import Path

import tiktoken

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))

# gpt-6-luna limits and input price (as of 2026-11; verify on the model page)
MAX_INPUT = 922_000     # keeps 128K of the 1.05M window free for the reply
LONG_CONTEXT = 272_000  # above this, the whole request bills at higher rates
INPUT_PRICE = 0.10      # USD per 1M input tokens, below the line

# Approximate: tiktoken has no gpt-6 entry, so borrow o200k_base (Day 4).
enc = tiktoken.get_encoding("o200k_base")


def budget_check(input_tokens):
    fits = input_tokens <= MAX_INPUT  # over it, the API returns a 400 error
    long = input_tokens > LONG_CONTEXT
    rate = INPUT_PRICE * 2 if long else INPUT_PRICE
    cost = input_tokens * rate / 1_000_000
    print(f"{input_tokens:>9,} in: fits={fits},",
          f"long_context={long}, input ${cost:.4f}")


docs = sorted((DATA_DIR / "docs").glob("*.md"))
lines = (DATA_DIR / "issues" / "issues.jsonl").read_text(encoding="utf-8")
issues = [json.loads(line) for line in lines.splitlines()]

parts = {
    "instructions": "You are Atlas. Answer from the text below; cite it.",
    "docs": "\n\n".join(p.read_text(encoding="utf-8") for p in docs),
    "issues": "\n\n".join(f"{i['title']}\n\n{i['body']}" for i in issues),
    "question": "How do leases and heartbeats interact?",
}
counts = {name: len(enc.encode(text)) for name, text in parts.items()}
for name, n in counts.items():
    print(f"{name:<13}{n:>8,}")

total = sum(counts.values())
budget_check(total)      # Orbit today
budget_check(total * 2)  # the same app after the corpus doubles
budget_check(total * 7)  # a corpus seven times larger
```

```text
instructions       13
docs           65,314
issues         78,358
question            8
  143,693 in: fits=True, long_context=False, input $0.0144
  287,386 in: fits=True, long_context=True, input $0.0575
1,005,851 in: fits=False, long_context=True, input $0.2012
```

Today, pasting everything fits and costs about a cent and a half of input per question. Double the corpus
and the input bill quadruples, because the request crosses the 272K line. At seven times the size the API
would refuse the request, so Atlas must choose what to send. The script needs no API key; for an exact
count near a limit, use the token-count endpoint from Day 4.

## Quick check

```toy quiz
{"questions": [
  {"q": "Users say your chatbot \"forgets\" the start of long conversations. The model is gpt-6-luna on the Responses API. What's the likely cause?",
   "options": ["The model's memory fills up and it discards old messages", "Your app, or the truncation=\"auto\" setting, dropped the oldest items to fit the window", "Attention weights fade for old tokens until they reach zero"],
   "answer": 1, "why": "The model keeps nothing between requests and the window is checked per request. By default an oversized request fails with a 400 error, so if the start is missing, the app or a setting dropped it."},
  {"q": "Each of your gpt-6-luna prompts is about 265,000 input tokens. A new doc adds 15,000 tokens to each. Above 272,000 input tokens, the whole request bills at 2× input and 1.5× output. What happens to the input bill?",
   "options": ["It rises by about 6%, in line with the extra tokens", "It roughly doubles, because the whole request now bills at the higher rate", "The requests fail, because they're past the limit"],
   "answer": 1, "why": "The surcharge applies to the whole request, not only the tokens past the line, and it raises no error. 280,000 tokens are far below the 922,000 input limit, so nothing fails."},
  {"q": "A needed fact sits in the middle of a 200,000-token prompt, well inside the window, and the model answers with a similar but wrong passage instead. What's the likely cause?",
   "options": ["Long inputs make models use facts less reliably, and look-alike passages make it worse", "The prompt overflowed the window, so the middle was cut", "The tokenizer drops text it can't fit"],
   "answer": 0, "why": "Fitting in the window doesn't mean the model will use everything. This is context rot: reliability drops as input grows, and on some models the middle of a prompt suffers most."}
]}
```

<details><summary>Go deeper: queries, keys and values, and testing long prompts</summary>

**Where the scores come from.** In step 1 you made up the scores. A real model turns each token's vector
into three new ones. The **query** says what this token is looking for ("ran" looks back for
something that can run). The **key** says what a token offers to be matched on ("worker" is an actor). The **value** is what a
token hands over when it's picked. Each query is compared with every key to get the scores, and the blend
is made of values. That's the fuzzy lookup from the SWE box, with learned keys. A real layer runs several
of these lookups side by side, called **heads**, each free to learn a different kind of link.

**Testing whether a model uses a long prompt.** The classic "needle in a haystack" test hides one odd
sentence in a long text and asks for it. Current models pass it, so a pass tells you little. A more
useful test, on your own data and at the sizes you plan to send:
- hide three invented facts (the needles) at different depths, say 10%, 50% and 90%;
- add near-miss distractors: a wrong version number, a beta instead of the final release;
- ask one question that needs all three facts;
- score needles found and traps taken, and run each size more than once.

A trap taken is the failure that hurts in production: a confident, plausible, wrong answer.
[Day 32](../../Phase_3_RAG/Day_032_long_context_vs_rag/long_context_vs_rag.md) uses this kind of
measurement to choose between long context and retrieval.

</details>

## Next

You can tell whether a prompt fits, but not how the model picks each next token; that's
[Day 6: Controlling Generation: Sampling & Reasoning Effort](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md).
