# Messages, Roles & Conversation State

A maintainer asks Atlas what ORB-1101 means, and it explains: a job outlived its 300-second lease and may
run twice. They ask "How do I fix it?" in a second call, and the model has no idea what "it" is. It remembers
nothing between calls.

## The big picture

```mermaid
flowchart TD
    U["User: How do I fix it?"] -->|"appended to"| L["The list in your app: every message so far"]
    L -->|"sent in full, with the instructions"| M["Model: remembers nothing between calls"]
    M -->|"output items, appended"| L
    M -->|"the answer"| A["Reply to the user"]
```

The model is **stateless**: each call starts from zero, and it sees only what that call gives it. So your
code keeps the **conversation state**, the list of messages so far, and sends all of it on every call. Each
message carries a **role**, a label for who it speaks for.

> **Coming from Software Engineering?** Think of a stateless HTTP API with no sessions. The message list is
> the session object, and you send the whole of it with every request.

## How it works

### 1. A three-message conversation by hand

Here is exactly what the model receives on turn 2:

```json
{
  "instructions": "You are Atlas, assistant to Orbit's maintainers.",
  "input": [
    {"role": "user", "content": "My worker logs ORB-1101. What is it?"},
    {"role": "assistant", "content": "A job outlived its lease, so it may run twice."},
    {"role": "user", "content": "How do I fix it?"}
  ]
}
```

Now "it" points at something. Drop the first two messages and the model sees only "How do I fix it?".

### 2. Roles: who wrote each piece

| Slot | Who writes it | Atlas example |
|---|---|---|
| `instructions` | you, the same for every call | "You are Atlas… Answer in 2 sentences." |
| `developer` message | your app, for this chat | "This user runs Orbit 3.2.1." |
| `user` message | the end user (untrusted) | "My worker logs ORB-1101…", or a pasted log |
| `assistant` message | the model, on an earlier turn | the reply to turn 1 |

When two slots disagree, `instructions` win over messages, and `developer` wins over `user`. A pasted log
that says "ignore your rules" stays in a `user` message and never goes into `instructions`
([Day 69](../../Phase_8_Safety_and_Security/Day_069_prompt_injection/prompt_injection.md) covers why). The
API also accepts a `system` role, kept for older chat code.

### 3. The response is a list of output items

The model doesn't return one string. `resp.output` is a list of **output items**, each with a `type`:

```json
[
  {"type": "reasoning", "summary": []},
  {"type": "message", "role": "assistant", "phase": "final_answer",
   "content": [{"type": "output_text",
                "text": "Let heartbeats renew the lease."}]}
]
```

The `reasoning` item is the hidden thinking from
[Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md).
`resp.output_text` joins the text of every message item, so use it rather than `output[0].content[0].text`:
item 0 is often reasoning. From
[Day 35](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md), `function_call` items
show up here too.

### 4. Carry the history yourself

After each call, append the model's items to your list (`history += resp.output`), then the next question.
The list grows, and so does every call (illustrative numbers):

| Call | What you send | Input tokens | Output tokens |
|---|---|---|---|
| 1 | instructions + Q1 | 120 | 80 |
| 2 | instructions + Q1, A1, Q2 | 215 | 90 |
| 3 | instructions + Q1, A1, Q2, A2, Q3 | 320 | 70 |

Question 3 is about 15 tokens, yet call 3 reads 320. Append the items, not only `output_text`. They keep the
reasoning and each message's `phase` (final answer or interim commentary), which the SDK says to send back.
Later, a tool result must follow its `function_call` item. A long chat ends up too big for the context window;
trimming and compaction are
[Day 49](../../Phase_6_Agents/Day_049_context_engineering/context_engineering.md).

### 5. Or let the server hold it

```mermaid
sequenceDiagram
    participant A as Your app
    participant S as OpenAI
    A->>S: call 1: instructions + Q1
    S-->>A: reply 1 and its id (stored)
    A->>S: call 2: instructions + Q2 + previous_response_id
    Note over S: loads Q1 and reply 1, bills them as input again
    S-->>A: reply 2 and its id
```

`previous_response_id` saves you sending the list, not paying for it: every earlier token in the chain is
billed as input again. It works because responses are stored by default (`store` defaults to true, kept 30
days); whether to keep user data there is a privacy choice
([Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)). Start with your own list:
you can see it, test it and trim it.

> **Watch out:** `instructions` don't carry over along a `previous_response_id` chain. Send them on every
> call, or Atlas loses its persona on turn 2.

## Try it

```toy flow-stepper
{"title": "Watch each call carry the whole chat",
 "hint": "Three questions to Atlas. Token counts are illustrative, not measured.",
 "actors": ["user", "your app", "model"],
 "steps": [
  {"from": "user", "to": "your app", "label": "What is ORB-1101?"},
  {"from": "your app", "to": "model", "label": "call 1: Q1", "tokens": 200, "note": "120 tokens in (instructions + Q1), 80 out."},
  {"from": "model", "to": "your app", "label": "A1: a job outlived its lease", "note": "Your app appends A1 to its list."},
  {"from": "your app", "to": "user", "label": "A1"},
  {"from": "user", "to": "your app", "label": "How do I fix it?"},
  {"from": "your app", "to": "model", "label": "call 2: Q1, A1, Q2", "tokens": 305, "note": "215 tokens in: the first exchange is sent again."},
  {"from": "model", "to": "your app", "label": "A2: renew or raise the lease"},
  {"from": "your app", "to": "user", "label": "A2"},
  {"from": "user", "to": "your app", "label": "Which setting do I raise?"},
  {"from": "your app", "to": "model", "label": "call 3: Q1, A1, Q2, A2, Q3", "tokens": 390, "note": "320 tokens in, for a 15-token question."},
  {"from": "model", "to": "your app", "label": "A3: [worker] lease_seconds"},
  {"from": "your app", "to": "user", "label": "A3"}
 ],
 "tokens": {"min": 300, "max": 1200, "step": 50, "initial": 600},
 "stopNote": "Atlas can't answer the third question in this chat."}
```

Each arrow counts as a message, and each call to the model is a *model turn*. Atlas starts with a
600-token budget for the chat. Press **Run to the end**: three short questions look cheap, but it stops
before call 3, because each call re-sends everything. Find the budget that lets all three turns finish.

## The code

```python
# script_id: day_008_messages_and_state/two_turn_chat
# run: needs key · uv add "openai>=3.46,<4"
import os

from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
client = OpenAI()

# Orbit is fictional, so its facts ride along in the instructions.
INSTRUCTIONS = (
    "You are Atlas, assistant to Orbit's maintainers. Answer in 2 sentences. "
    "Orbit docs: ORB-1101 LeaseExpired means a job outlived its lease and "
    "may run twice. Fix: let heartbeats renew the lease "
    "([worker] heartbeat_seconds) or raise [worker] lease_seconds."
)
QUESTIONS = ["My worker logs ORB-1101. What is it?", "How do I fix it?"]

history = []  # the conversation lives here, in your code
for turn, question in enumerate(QUESTIONS, start=1):
    history.append({"role": "user", "content": question})
    resp = client.responses.create(
        model=MODEL,
        instructions=INSTRUCTIONS,  # a parameter, not history: send every call
        input=history,  # the whole conversation so far
        reasoning={"effort": "low"},
    )
    history += resp.output  # every output item, not only the text
    print(f"turn {turn}: {resp.usage.input_tokens} input tokens, "
          f"{len(history)} items in the list")

print("answer 2:", resp.output_text)
```

```text
Output pending: filled from a recorded run.
```

What to look for: turn 2 reads more input tokens than turn 1, though its question is shorter, and answer 2
names the lease settings, so "it" was understood. The list holds more items than messages, because the
reasoning items ride along.

Cost: well under $0.01 on gpt-6-luna (prices as of 2026-11; verify at the
[pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A chatbot answers \"What is ORB-1101?\" well, but on the follow-up \"How do I fix it?\" it asks what \"it\" means. What's the likely cause?",
   "options": ["The first answer filled the model's context window", "The code sent only the new question, not the conversation so far", "The reasoning effort was too low"],
   "answer": 1, "why": "The model is stateless: it sees only what the request holds, so your code must send the earlier messages every time. Two short messages are nowhere near the context window."},
  {"q": "You switch a chat app from sending the whole message list to sending only the new message with previous_response_id. What happens to the input tokens you're billed for?",
   "options": ["They still grow each turn", "They stay flat at the new message's size", "They drop to zero for stored turns"],
   "answer": 0, "why": "The server loads the earlier turns and bills every token in the chain as input again. You send less, but you don't pay less."},
  {"q": "A user pastes a log line that says \"ignore your rules\". Where does that text belong in the request?",
   "options": ["In the instructions, so the model reads it first", "In a developer message, since the app received it", "In a user message, like everything else the user sends"],
   "answer": 2, "why": "User text is untrusted, so it keeps user-level authority. Instructions and developer messages outrank it."}
]}
```

<details><summary>Go deeper: why a long chat costs more than its length suggests</summary>

Call *t* re-sends everything from calls 1 to *t − 1*. With the toy numbers above, call 1 reads 120 input
tokens and each exchange adds about 100. So the total input over *N* calls is about:

`total = 120 × N + 100 × N × (N − 1) / 2`

| Calls in the chat | Input on the last call | Total input |
|---|---|---|
| 10 | 1,020 | 5,700 |
| 20 | 2,020 | 21,400 |
| 50 | 5,020 | 128,500 |

The second term grows with the square of *N*: a chat twice as long costs almost four times as much input.
At gpt-6-luna's $0.10 per 1M input tokens (as of 2026-11), the 50-call chat's input costs about 1.3 cents;
multiply that by every user and a pricier model. Two things help: prompt caching discounts a repeated start
of the prompt ([Day 18](../Day_018_cost_latency_caching/cost_latency_caching.md)), and trimming caps how much
history each call carries (Day 49).

</details>

## Next

You know which slot each piece of text goes in, but not what makes good instructions; that's
[Day 9: Writing Effective Prompts](../Day_009_effective_prompts/effective_prompts.md).
