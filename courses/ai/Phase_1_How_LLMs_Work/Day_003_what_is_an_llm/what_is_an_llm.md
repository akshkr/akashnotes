# What an LLM Is (and Isn't)

Orbit's docs define error ORB-1101 as `LeaseExpired`: a job outlived its lease, so it may run twice. Ask a
model what ORB-1101 means and it may reply, fluently, that it's a broker login failure. Orbit is fictional,
so the model has never read those docs, and nothing in it noticed.

## The big picture

```mermaid
flowchart TB
    T["Training text: web, books, code"] -->|"patterns stored as"| W["Weights"]
    W --> M["Model"]
    C["Context: all the text so far"] --> M
    M -->|"scores every possible next token"| P["Pick one token"]
    P -->|"append it, then repeat"| C
    P -->|"end-of-reply token or length limit"| R["The reply"]
```

A **large language model (LLM)** writes one token at a time, and a token is a word or part of one
([Day 4](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md)). Each step scores what usually comes next,
given the **context** (the text so far), and appends one pick. The scores come from the **weights**: billions
of numbers learned from training text (the primer [Model Words](../../Appendix_Primers/A11a_model_words.md)
explains them). Nothing in the loop looks anything up or checks a fact.

> **Coming from Software Engineering?** Treat a model call as a stateless handler over a frozen build:
> `generate(context) -> text`, with a random pick at each step. Session state lives in your app, and you send
> it every time.

## How it works

### 1. Predict one token

Take the context `Orbit retries failed jobs with exponential`. A model might score the next token like this
(toy probabilities):

| Next token | Probability |
|---|---|
| `backoff` | 0.62 |
| `delay` | 0.18 |
| `retries` | 0.09 |
| everything else | 0.11 |

Pick `backoff`, append it and score again: `and`, then `jitter`. The sentence is true, since Orbit's retry
docs describe exponential backoff with jitter. But `jitter` won because it often follows `backoff and` in
text about retries, not because anything read Orbit's docs.

### 2. Pretraining, then post-training

```mermaid
flowchart TB
    D["Web, books, code"] -->|"pretraining: predict the next token"| B["Base model"]
    B -->|"post-training: example chats and ratings"| I["Instruct model"]
    I -->|"weights frozen; knowledge ends at the cutoff"| A["The model behind your API call"]
```

**Pretraining** nudges the weights toward whatever came next, across trillions of tokens. The result, a
**base model**, only continues text: ask it a question and it may write three more questions. **Post-training**
turns it into an **instruct model**, teaching it the assistant's shape from example conversations and from
ratings of which answer people prefer.

### 3. Four things follow

| What you see | Why | Example |
|---|---|---|
| Answers vary | Each step picks from the scores, often at random ([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md)) | Asked for a feature name three times, it may say `Ripen`, `Escalate`, `Ripen` |
| It has a knowledge cutoff | Training text stops at a date, and using the model teaches it nothing | `gpt-6-luna`'s cutoff is 2026-05-18; openai 3.0.0 shipped on 2026-08-12, so Luna can't know it |
| It forgets between calls | Each call runs the loop over only the text you send ([Day 8](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md)) | Say "my worker is kestrel-7" in one call; the next call can't tell you its name |
| It can be confidently wrong | Training rewards plausible text, and no step checks a source | ORB-1101 explained as a login failure |

Luna's cutoff date is from OpenAI's [model page](https://developers.openai.com/api/docs/models/gpt-6-luna)
(as of 2026-11; verify). The last row has a name: a **hallucination** is fluent, confident output that no
source supports. A database returns the stored row or nothing; a model returns the most plausible text either
way.

> **Watch out:** Don't ask a model for its own cutoff, context size or price. Its answer is a plausible
> continuation too; read the provider's model page.

## When to use it

The fix for each limit is to put what the model lacks into the context, or to keep it out of the model's job.

| Fit | Tasks | What to do |
|---|---|---|
| Good fit | Rewrite, summarize, classify, translate, extract from text you provide, draft code | Call the model; check its outputs against answers you know, an **eval** ([Day 20](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md)) |
| Needs help | Fresh or private facts; a guaranteed format; memory of past turns | Retrieval ([Day 28](../../Phase_3_RAG/Day_028_rag_pipeline/rag_pipeline.md)), structured outputs ([Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md)), history kept in your app (Day 8) |
| Poor fit | Exact math, counting, totals over data, anything that must be right every time | Compute it in code, or give the model a tool ([Day 35](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md)) |

## The code

```python
# script_id: day_003_what_is_an_llm/probe_model
# run: needs key · uv add "openai>=3.46,<4"
import os
from importlib.metadata import version

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
client = OpenAI()


def ask(prompt: str) -> str:
    resp = client.responses.create(model=MODEL, input=prompt)
    return resp.output_text.strip()


# Same prompt three times: each reply is picked token by token.
NAME_PROMPT = (
    "Suggest a one-word name for a feature that raises the priority "
    "of jobs that have waited too long. Reply with the word only."
)
for run in range(1, 4):
    print(f"run {run}: {ask(NAME_PROMPT)}")

# A question past the cutoff: openai 3.0.0 shipped after Luna's cutoff.
VERSION_PROMPT = (
    "What is the latest released version of the openai Python package? "
    "Reply with the version number only."
)
installed = version("openai")  # what uv installed: 3.x, past Luna's cutoff
reply = ask(VERSION_PROMPT)
print(f"\nmodel says: {reply}")
print(f"installed:  {installed}")
print("same" if installed in reply else "different: past the cutoff")
```

```text
Output pending: filled from a recorded run.
```

Look for runs that disagree, and for a version older than the one you installed: Luna's training text ends
before 3.0.0 existed. A `same` would be luck, or a model trained after 3.0.0 shipped; set `ATLAS_MODEL` to
try another model and compare.

Cost: well under $0.01 on gpt-6-luna: four short calls, hidden reasoning tokens included, at $0.10 per 1M
input tokens and $0.50 per 1M output (prices as of 2026-11; verify at the [pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "Your test asserts that an LLM's reply equals \"Ripen\". It passed yesterday and fails today, with no code change. What's the likely cause?",
   "options": ["The provider changed the API overnight", "Each reply is picked token by token from probabilities, so the same prompt can give a different word", "The model learned from yesterday's call and changed its answer"],
   "answer": 1, "why": "Generation picks from the model's scores at each step, so replies vary. Test properties (one word, from an allowed list), not exact strings."},
  {"q": "A model confidently explains an error code from your company's private library, and the explanation is wrong. Why?",
   "options": ["It never saw your docs, so it wrote the most plausible-sounding explanation", "It read an old version of your docs during training", "Your account gets a smaller model that knows less"],
   "answer": 0, "why": "A model continues text plausibly; nothing checks a source. Without your docs in the prompt, a fluent made-up answer is a likely output."},
  {"q": "You tell a model your worker's name in one API call. In the next call it doesn't know the name. What's the fix?",
   "options": ["Wait: the model trains on recent calls overnight", "Send the earlier messages again with the new call", "Ask more firmly in the second call"],
   "answer": 1, "why": "Each call sees only the text sent with it, and using a model never changes its weights. Chat apps seem to remember because they re-send the conversation."}
]}
```

<details><summary>Go deeper: why plausible and true come apart, and what the API stores</summary>

A model learns what text usually says, weighted by how often it says it. Imagine three old blog posts that
say Orbit's lease is 60 seconds, and the current docs that say 300 (the real default). Counted as text,
`60` follows "the lease is" three times out of four, so the stale value is the more plausible continuation.
Real models are far richer than counting, and post-training pushes them to hedge and to prefer good sources.
The pull toward what text usually says never goes away.

The loop also has no built-in "I'm unsure" state: it always produces some next token. "I don't know" is
itself a continuation, one that post-training made more likely in the right places. That's why hedging
varies so much between models and prompts.

One more trap: the Responses API stores each response by default (`store` defaults to true, kept for 30
days). That's a log you can fetch, not memory. A new call sees an earlier one only if you link them, which
Day 8 covers.

</details>

## Next

You know the model reads tokens, but not yet how text splits into them or what one costs; that's
[Day 4: Tokens: How Models Read Text](../../Phase_1_How_LLMs_Work/Day_004_tokens/tokens.md).
