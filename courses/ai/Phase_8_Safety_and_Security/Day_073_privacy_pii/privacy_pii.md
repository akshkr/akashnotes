# Privacy & PII

One email in an Orbit issue gets copied into five stores before anyone asks to erase it. Issue #170 ends with a signature: Jane Doe, `jane.doe@example.com`, `555-0148`. Once Atlas indexes it and answers one question, that email sits in the index, the eval snapshot, a trace, the answer cache and OpenAI's stored responses.

## The big picture

```mermaid
flowchart TD
    I["Issue 170: name, email, phone"] --> D{"Redacted at the door?"}
    D -->|"yes"| S["Every store holds placeholders"]
    D -->|"no"| X["Five raw copies to hunt down"]
    R["Erasure request"] --> E["Delete in every store"]
    E --> V["Search every store: 0 hits"]
```

**PII** (personally identifiable information) is any data that points to a person: a name, an email, a phone number, an address. **Redaction** replaces each piece with a placeholder such as `<EMAIL_ADDRESS>` before the text goes anywhere. **Retention** is how long a store keeps data before deleting it. Redact at the door, and erasure shrinks to deleting the source and proving the rest are clean.

> **Coming from Software Engineering?** Erasure is a cascading delete with no foreign keys. Chunks, traces and cached answers are copies of the issue's text, not rows that point at it, so you need a list of stores and a search that proves each one is clean.

## How it works

### 1. Follow one email

```mermaid
flowchart TD
    S[("Issue 170 row")] -->|"chunk and embed"| I[("Index: text and vector")]
    I -->|"export for evals"| N[("snapshots/all")]
    I -->|"retrieved"| P["Prompt"]
    P -->|"span attributes"| T[("Trace")]
    P -->|"store on by default"| O[("OpenAI: 30 days")]
    P -->|"answer and sources"| C[("Answer cache")]
```

Deleting the issue row deletes none of these. `snapshots/all` is the full index copy [Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md) writes for evals. [Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md)'s call log isn't on the list: it keeps ids and counts, never prompts. A vector looks like a list of numbers, but it was computed from the text and can leak parts of it, so a vector of raw PII is PII too.

### 2. Redact one signature by hand

```text
before:  Jane Doe, Platform Team
         jane.doe@example.com | 555-0148
after:   <PERSON>, Platform Team
         <EMAIL_ADDRESS> | <PHONE_NUMBER>
```

Each span becomes its type. Atlas still knows a person left an email and a phone, which is all an answer about `ORB-1002` needs. When the model must tell two people apart, number them (`<EMAIL_1>`, `<EMAIL_2>`) and keep the mapping in a separate, locked-down store.

### 3. Detect with Presidio

**Presidio** is an open-source PII toolkit. Its *analyzer* runs recognizers (regex patterns, plus a small model from the spaCy text library that tags names) and returns each span with a type and a score from 0 to 1. Its *anonymizer* swaps those spans for placeholders. On the signature, the built-in recognizers found:

| Span | Type | Score |
|---|---|---|
| `Jane Doe` | `PERSON` | 0.85 |
| `jane.doe@example.com` | `EMAIL_ADDRESS` | 1.00 |
| `555-0148` | missed | |

Left unfiltered, it also tags `jane.do` and `example.com` inside the email as URLs, so list the types you want and set a minimum score.

> **Watch out:** A detector is only as good as its match on your data. Presidio's phone recognizer skips Orbit's 7-digit `555-0148`, so test it on real samples and add a pattern for every shape it misses.

### 4. Turn off provider storage

The Responses API keeps a copy of its own: `store` defaults to true, and a stored response is kept 30 days so `previous_response_id` can chain to it ([Day 8](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md)). Send `store=False` and you carry the history yourself: replay every output item, including reasoning items, which then come back encrypted in `encrypted_content`.

| What OpenAI holds | Kept for |
|---|---|
| A response with `store` left on | 30 days |
| A response with `store=False` | not stored for later calls |
| Background mode, even with `store=False` | about 10 minutes, for polling ([Day 78](../../Phase_9_Production/Day_078_async_jobs/async_jobs.md)) |
| Conversation items | no 30-day expiry: delete them yourself |
| Any call from a zero data retention (ZDR) project | `store` is forced to false |

ZDR is a setting on an OpenAI organization or project. OpenAI's abuse-monitoring logs, kept to catch misuse, follow their own schedule (⚠ verify the period, and who can get ZDR, in the [data controls guide](https://developers.openai.com/api/docs/guides/your-data)). Your own stores need a retention number too: issue #184's log pipeline keeps logs for 13 months.

### 5. Erase everywhere, then prove it

```mermaid
sequenceDiagram
    participant R as Erasure request
    participant F as forget_user
    participant DB as Issues DB
    participant IX as Index
    participant M as Memory
    participant C as Answer cache
    participant O as OpenAI
    R->>F: erase user slate-ripple
    F->>DB: collect the name, email and phone
    F->>DB: delete the issue rows
    F->>IX: delete issue-170's chunks, rebuild snapshots/all
    F->>M: forget_source("issue:170")
    F->>C: drop answers that cite issue-170
    F->>O: delete stored responses by their resp_ ids
    F->>F: search every store for each value
    F-->>R: 0 hits
```

The **right to erasure** lets a person ask you to delete their data, under laws such as the EU's GDPR. Collect the values first: once you redact at the door, the issue row is the only place that holds them, and the final search needs them. Three stores need more than a delete by doc id:

- **Memory.** [Day 50](../../Phase_6_Agents/Day_050_agent_memory/agent_memory.md) refuses notes with an email, but a note can still quote the issue. Every note keeps its source, so R3's `forget_source("issue:170")` deletes them all.
- **Stored responses.** Deleting one needs its `resp_…` id, and Day 12's log keeps only `request_id`. Log `response.id` too, or send `store=False` so there's nothing to delete.
- **Traces** ([Day 42](../../Phase_5_Evaluation_and_Observability/Day_042_tracing_observability/tracing_observability.md)) can't be edited line by line. If the search finds a hit in one, delete that trace or wait out its retention.

The index comes from [Day 26](../../Phase_3_RAG/Day_026_pgvector_search/pgvector_search.md) and the answer cache from [Day 85](../../Phase_9_Production/Day_085_caching_cost_scale/caching_cost_scale.md).

## When to use it

Mask before embedding, or after retrieval?

| | Mask before embedding | Mask after retrieval |
|---|---|---|
| The embedding API receives | placeholders | raw PII |
| The index holds | placeholders: a leak exposes no one | raw PII: a leak exposes everyone |
| Erasure in the index | delete the doc | delete the doc, then search for leftovers |
| Find issues by email | impossible | works, behind [Day 27](../../Phase_3_RAG/Day_027_hybrid_search/hybrid_search.md)'s permission filters |
| Use it when | answers never need the value (Atlas) | the lookup is the feature (a support CRM) |

Mask before embedding unless a feature needs the raw value. If one does, filter by permission before ranking and mask before the prompt.

## The code

The spaCy model installs from its wheel: `uv add "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"` (13 MB).

```python
# script_id: day_073_privacy_pii/redact_issue
# run: runs · uv add presidio-analyzer presidio-anonymizer + en_core_web_sm
#   (en_core_web_sm: spaCy's small English model, a wheel on GitHub)
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine

# Issue 170's signature, word for word, minus its address line
# (Orbit's PII is synthetic)
SIGNATURE = ("Thanks,\n"
             "Jane Doe, Platform Team\n"
             "jane.doe@example.com | 555-0148")
WANTED = ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER"]

# Name the small spaCy model; a bare AnalyzerEngine() fetches a 401 MB one
config = {"nlp_engine_name": "spacy",
          "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}]}
nlp = NlpEngineProvider(nlp_configuration=config).create_engine()
analyzer = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
anonymizer = AnonymizerEngine()

def redact(text: str) -> str:
    found = analyzer.analyze(text=text, language="en", entities=WANTED,
                             score_threshold=0.4)
    for r in sorted(found, key=lambda r: r.start):
        span = text[r.start:r.end]
        print(f"  found {r.entity_type:14} {r.score:.2f}  {span}")
    return anonymizer.anonymize(text=text, analyzer_results=found).text

print("Built-in recognizers:")
print(redact(SIGNATURE))

# Orbit's phone numbers have 7 digits, a shape the built-in one skips
short_phone = PatternRecognizer(
    supported_entity="PHONE_NUMBER",
    patterns=[Pattern(name="nnn-nnnn", regex=r"\b\d{3}-\d{4}\b", score=0.6)])
analyzer.registry.add_recognizer(short_phone)

print("\nWith a pattern for 7-digit phones:")
print(redact(SIGNATURE))
```

```text
Built-in recognizers:
  found PERSON         0.85  Jane Doe
  found EMAIL_ADDRESS  1.00  jane.doe@example.com
Thanks,
<PERSON>, Platform Team
<EMAIL_ADDRESS> | 555-0148

With a pattern for 7-digit phones:
  found PERSON         0.85  Jane Doe
  found EMAIL_ADDRESS  1.00  jane.doe@example.com
  found PHONE_NUMBER   0.60  555-0148
Thanks,
<PERSON>, Platform Team
<EMAIL_ADDRESS> | <PHONE_NUMBER>
```

The first pass leaves the phone in clear text; one pattern recognizer fixes it. Call `redact()` at the door, before chunking, logging or tracing, so nothing downstream sees the raw text.

## Quick check

```toy quiz
{"questions": [
  {"q": "After an erasure request, you deleted a user's issue rows, but a search still finds their email in your RAG index. What went wrong?",
   "options": ["The delete didn't commit", "The index holds copies of the text that the row delete never touched", "Search engines cache old results"],
   "answer": 1, "why": "Chunks and vectors are copies, not rows that point at the issue. Each store needs its own delete, then a search to prove it."},
  {"q": "A team sends store=False on every Responses API call. What stops working?",
   "options": ["Chaining a call with previous_response_id", "Structured outputs", "Streaming"],
   "answer": 0, "why": "previous_response_id points at a stored response. With store=False nothing is stored, so the app sends the history itself."},
  {"q": "A PII detector redacts the name and email in a support ticket but leaves the 7-digit phone 555-0148. What's the fix?",
   "options": ["Lower the score threshold to 0", "Add a pattern recognizer for that phone shape", "Switch to a larger language model"],
   "answer": 1, "why": "The built-in phone recognizer never matched that shape, so no threshold helps. A pattern for the shape your data uses does."}
]}
```

<details><summary>Go deeper: pseudonyms that match across documents</summary>

Numbered placeholders restart in every document: issue #13's `<EMAIL_1>` and issue #170's `<EMAIL_1>` are different people. To join across the corpus ("every issue from this reporter"), derive the tag from a keyed hash (HMAC) of the value, for example the first 8 hex characters of HMAC-SHA256 under a secret key.

A plain SHA-256 isn't enough. Anyone with a list of likely emails can hash each one and match the tags. With HMAC, the key lives in your secret store, and the tags mean nothing without it. Erasure stays simple: delete the person's row in the mapping store, and nothing maps the tags left behind back to them.

</details>

## Next

Redaction keeps personal data out of your stores, but a tool with broad access can still read the source; [Day 74: Least Privilege, Secrets & Securing MCP](../../Phase_8_Safety_and_Security/Day_074_least_privilege_mcp_security/least_privilege_mcp_security.md) narrows what each tool may touch.
