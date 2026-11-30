# Tokens: How Models Read Text

The titles and bodies of Orbit's 240 issues hold 32,001 words. The usual rule of thumb, tokens ≈ words ×
1.33, predicts 42,561 tokens. OpenAI's `o200k_base` tokenizer counts 78,339, almost twice as many, and you
pay per token.

## The big picture

```mermaid
flowchart LR
    T["Issue text"] -->|"tokenizer splits it"| K["Tokens: a list of integer IDs"]
    K -->|"the model reads"| M["Model"]
    K -->|"you pay per token"| B["Your bill"]
    K -->|"must fit inside"| W["Context window"]
```

Words never reach the model. A **token** is a chunk of text, often a word or part of one, with an ID from a
fixed list. The **tokenizer** turns text into tokens and back. The **context window** is the most tokens one
request can hold. So the model reads, bills and limits your text in tokens, and you measure in tokens too.

> **Coming from Software Engineering?** A tokenizer is like a character encoding one level up: UTF-8 maps
> characters to bytes, a tokenizer maps chunks of text to integer IDs. One word isn't always one token, as one
> character isn't always one byte.

## How it works

### 1. Text splits into shared pieces

```mermaid
flowchart LR
    A["heartbeat_seconds"] -->|"heartbeat +"| S["_seconds"]
    B["lease_seconds"] -->|"lease +"| S
    C["max_delay_seconds"] -->|"max + _delay +"| S
    S -->|"one shared piece"| L["What the model learned about '_seconds' applies to all three"]
```

These are the real pieces OpenAI's `o200k_base` tokenizer makes from three Orbit config keys. Frequent
chunks get their own entry, so the model learns them once and reuses them everywhere.

### 2. BPE picks the pieces

Most tokenizers learn their pieces with **BPE (byte-pair encoding)**: start from single characters, then
keep gluing together the pair of neighbours seen most often. Try three merges on `low lower lowest` (pairs
never cross a space; a tie goes to the pair seen first):

| Merge | Most frequent pair | Words afterwards |
|---|---|---|
| start | | `l o w` · `l o w e r` · `l o w e s t` |
| 1 | `l` + `o` (3 times) | `lo w` · `lo w e r` · `lo w e s t` |
| 2 | `lo` + `w` (3 times) | `low` · `low e r` · `low e s t` |
| 3 | `low` + `e` (2 times) | `low` · `lowe r` · `lowe s t` |

Merge 3 gives `lowe` + `r`, not `low` + `er`: BPE counts and knows no grammar, which is why token edges look
odd. The pieces it keeps form the **vocabulary**; `o200k_base` stops at about 200,000 entries.

### 3. You pay for tokens in and tokens out

Trace one Orbit issue: issue 188, a question in Japanese, is 280 tokens. Atlas sends it to `gpt-6-luna`
and gets a triage reply back; assume 150 tokens.

```mermaid
flowchart LR
    I["Issue 188: 280 tokens in"] -->|"input: $0.10 per 1M"| M["gpt-6-luna"]
    M -->|"output: $0.50 per 1M"| O["Triage reply: 150 tokens out"]
```

For 1,000 issues like it, the cost is tokens × price on each side. Input is 280,000 × $0.10 / 1M = $0.028;
output is 150,000 × $0.50 / 1M = $0.075. The shorter side costs more, because an output token costs five
times as much. Hidden reasoning tokens bill as output too
([Day 6](../../Phase_1_How_LLMs_Work/Day_006_sampling_reasoning_effort/sampling_reasoning_effort.md)).
Prices are as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing). They're per million
tokens, as in [Day 2](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md).

### 4. Where tokens surprise you

Rare strings have no entry of their own, so they break into small pieces:

| Orbit text | Words | Tokens | What the model sees |
|---|---|---|---|
| `ORB-1301` (error code) | 1 | 4 | `ORB` `-` `130` `1` |
| `/app/orbit.toml` (config path) | 1 | 5 | `/app` `/or` `bit` `.tom` `l` |
| `2025-11-06T06:41:09Z` (log time) | 1 | 13 | `202` `5` `-` `11` `-` `06` `T` … |
| Issue 188 (Japanese) | 67 | 280 | about 4 tokens per "word" |

The model never sees "1301" as one unit, which is one reason it can miscopy an error code. Japanese puts no
spaces between words, so a word count misses most of issue 188.

## Try it

```toy tokenizer
{"title": "Tokenize Orbit text",
 "initial": "ORB-1301: job moved to the DLQ at 2025-11-06T06:41:09Z\ncron式で ORB-1401 が発生します"}
```

Watch the token count pull away from the word count on the error codes and the Japanese line (from issue
188's title). Then type a plain English sentence and compare.

## The code

```python
# script_id: day_004_tokens/count_issues
# run: runs · uv add tiktoken
import json
import os
from pathlib import Path

import tiktoken

DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
INPUT_PRICE = 0.10  # gpt-6-luna, USD per 1M input tokens (as of 2026-11; verify)

# Approximate: tiktoken has no gpt-6 entry, so borrow GPT-5's tokenizer by name.
enc = tiktoken.get_encoding("o200k_base")

for text in ["ORB-1301", "/app/orbit.toml", "2025-11-06T06:41:09Z"]:
    pieces = [enc.decode([i]) for i in enc.encode(text)]
    print(f"{text!r}: {len(pieces)} tokens {pieces}")

lines = (DATA_DIR / "issues" / "issues.jsonl").read_text(encoding="utf-8").splitlines()
issues = {i["id"]: f"{i['title']}\n\n{i['body']}" for i in map(json.loads, lines)}

one = issues[188]  # the Japanese issue
print(f"\nissue 188: {len(one.split())} words -> {len(enc.encode(one))} tokens")

words = sum(len(t.split()) for t in issues.values())
tokens = sum(len(enc.encode(t)) for t in issues.values())
guess = round(words * 1.33)
print(f"all {len(issues)}: {words:,} words -> {tokens:,} tokens",
      f"(words x 1.33 guessed {guess:,})")
print(f"input cost on gpt-6-luna: ${tokens * INPUT_PRICE / 1_000_000:.4f}")
```

```text
'ORB-1301': 4 tokens ['ORB', '-', '130', '1']
'/app/orbit.toml': 5 tokens ['/app', '/or', 'bit', '.tom', 'l']
'2025-11-06T06:41:09Z': 13 tokens ['202', '5', '-', '11', '-', '06', 'T', '06', ':', '41', ':', '09', 'Z']

issue 188: 67 words -> 280 tokens
all 240: 32,001 words -> 78,339 tokens (words x 1.33 guessed 42,561)
input cost on gpt-6-luna: $0.0078
```

The rule of thumb was 46% short, because code, logs and paths cost far more per word than prose. Sending all
240 issues as input costs under a cent, and the script needs no API key. For an exact count, such as a
prompt near the window's limit, ask the API: `client.responses.input_tokens.count(model=MODEL, input=text)`.
It also counts the formatting tokens the API wraps around your text.

> **Watch out:** `tiktoken.encoding_for_model("gpt-6-luna")` raises `KeyError`, because tiktoken has no GPT-6
> entry. Load `o200k_base` by name and label the count approximate; never fall back to 0 tokens in silence.

## Quick check

```toy quiz
{"questions": [
  {"q": "You estimated tokens for 1,000 support tickets, full of stack traces and log lines, as words × 1.33. The real count is almost double. What's the likely cause?",
   "options": ["The API bills the model's reply as input too", "Logs, paths and error codes split into many tokens per word", "The tokenizer counts each word twice"],
   "answer": 1, "why": "Rare strings like timestamps and error codes have no vocabulary entry of their own, so they break into small pieces: one log timestamp can be 13 tokens."},
  {"q": "A call to gpt-6-luna sends 280 input tokens and gets a 150-token reply. Input costs $0.10 and output $0.50 per million tokens. Which side of the bill is bigger?",
   "options": ["The input, because it has more tokens", "The output, because 150 × $0.50 is more than 280 × $0.10", "Neither: they cost the same, because the price is per request"],
   "answer": 1, "why": "Output tokens cost five times as much here, so a short reply can cost more than a long prompt."},
  {"q": "tiktoken.encoding_for_model(\"gpt-6-luna\") raises KeyError in your cost script. What's the best fix?",
   "options": ["Catch the error and count 0 tokens", "Use GPT-5's tokenizer (o200k_base) and label the count approximate", "Count words instead and multiply by 1.33"],
   "answer": 1, "why": "tiktoken has no GPT-6 entry. A borrowed tokenizer is close enough for planning, and the label stops anyone treating it as exact; a silent 0 makes every request look free."}
]}
```

<details><summary>Go deeper: bytes, emoji and spelling</summary>

Modern tokenizers run BPE over UTF-8 bytes, not characters. The 256 possible bytes are the base
vocabulary, so any text encodes, with no "unknown word" case. Rare characters get fewer merges: the
🚀 emoji is 2 tokens in `o200k_base`, and decoding either one alone gives a broken character.

Spelling suffers because the model gets IDs, not letters. At the start of a text, `strawberry` is three
tokens: `st`, `raw` and `berry`. Counting its r's, reversing a string or copying `ORB-1301` exactly all
mean reasoning about the inside of tokens the model never sees spelled out.

</details>

## Next

You can price a prompt but can't yet tell whether it fits; that's
[Day 5: Inside the Transformer: Attention & Context Windows](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md).
