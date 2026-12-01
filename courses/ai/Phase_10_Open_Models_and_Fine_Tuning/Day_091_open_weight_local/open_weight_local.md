# Open-Weight Models & Local Inference

Issue 13 holds a password, an email and a phone number, and Atlas sends it all to OpenAI. Ten of Orbit's 240 issues carry personal data like this (all fake, but real teams get the real thing). Some teams may not let that text leave the building.

## The big picture

```mermaid
flowchart TD
    A["Atlas code"] --> S["OpenAI SDK"]
    S -->|"default base_url"| C["api.openai.com"]
    S -->|"base_url = localhost:11434/v1"| O["Ollama on your laptop"]
    C --> H["Hosted model, billed per token"]
    O -->|"loads once"| W["Open-weight model in RAM"]
```

An **open-weight model** is a model whose trained numbers, the **weights**, are published as a file you can download. **Ollama** is a free app that downloads those files and serves them on your machine at port 11434. It speaks the same API as OpenAI, so Atlas keeps its code and changes one setting, **`base_url`**: the address the SDK sends requests to.

> **Coming from Software Engineering?** Ollama is Docker for models: you `pull` a tag once, and a background service runs it on a local port.

## How it works

### 1. Decide why you'd run it yourself

| Reason | What you get | What you give up |
|---|---|---|
| Privacy | issue 13 never leaves the laptop | the strongest hosted models |
| Offline | works on a plane or a locked-down network | speed: your hardware sets it |
| Cost shape | no per-token bill | you buy and run the hardware |
| Control | nobody retires your model ([Day 7](../../Phase_1_How_LLMs_Work/Day_007_choosing_a_model/choosing_a_model.md)) | you pin, update and monitor it |

Local is the wrong choice when your evals show a quality gap you can't accept, or when many users must be served at once ([Day 93](../Day_093_vllm_serving/vllm_serving.md) covers that).

### 2. Read the licence before you ship

"Open weights" isn't "open source": you often get no training data or code, and the licence on the model card decides what you may do. Size is quoted in **billions of parameters** (the `4b` or `20b` in a name), the count of numbers in the file. [Primer A11b](../../Appendix_Primers/A11b_training_vocabulary.md) explains parameters and memory if they're new.

| Model (publisher) | Ollama tag | Download | Licence |
|---|---|---|---|
| gpt-oss 20B (OpenAI) | `gpt-oss:20b` | 13.8 GB | Apache-2.0 (⚠ verify) |
| Qwen3 4B Instruct (Alibaba) | `qwen3:4b-instruct-2507-q4_K_M` | 2.5 GB | Apache-2.0 (⚠ verify) |
| Llama 3.2 3B (Meta) | `llama3.2:3b` | 2.0 GB | read the model card (⚠ verify) |
| Gemma 3 4B (Google) | `gemma3:4b` | 3.4 GB | read the model card (⚠ verify) |
| Phi-4 mini (Microsoft) | `phi4-mini` | 2.5 GB | read the model card (⚠ verify) |

A **model tag** is the `name:variant` string you pull. Sizes are from the Ollama registry as of 2026-11. Check each licence on the model card of the exact size you ship. Day 7's `gpt-oss-120b` is the 65.4 GB larger version of the first row.

### 3. Check that it fits

```mermaid
flowchart TD
    R{"How much RAM?"} -->|"8 GB"| A["qwen3:4b-instruct-2507-q4_K_M, 2.5 GB"]
    R -->|"16 GB"| B["qwen3:8b, 5.2 GB"]
    R -->|"32 GB or more"| C["gpt-oss:20b, 13.8 GB"]
```

The model has to fit in memory with room left for the OS, the browser and an embedding model. On an 8 GB laptop with about 5 GB in use (illustrative), the 2.5 GB Qwen tag fits; `gpt-oss:20b` doesn't, and the machine starts swapping to disk. Phase 10 uses that Qwen tag throughout, because [Day 95](../Day_095_lora_finetuning/lora_finetuning.md) fine-tunes the same model.

### 4. Swap `base_url`, and know what doesn't come along

Install Ollama, run `ollama pull qwen3:4b-instruct-2507-q4_K_M`, then build the client from [Day 12](../../Phase_2_Building_with_LLM_APIs/Day_012_openai_sdk_production/openai_sdk_production.md) with `base_url="http://localhost:11434/v1/"` and `api_key="ollama"`. The SDK needs a key; Ollama ignores it. Change the model name and the address together: the Qwen tag sent to `api.openai.com` comes back as an error saying the model doesn't exist.

| Feature | OpenAI | Ollama's `/v1` |
|---|---|---|
| `responses.create`, `output_text` | yes | yes (Ollama v0.13.3 and later) |
| Server-held history (`previous_response_id`) | yes ([Day 8](../../Phase_2_Building_with_LLM_APIs/Day_008_messages_and_state/messages_and_state.md)) | no: it keeps no state, so re-send the history yourself |
| Hosted tools such as `file_search` | yes | no: run your own retrieval (⚠ verify) |
| Reasoning-token counts | yes | may be missing |

[Day 2's Go deeper](../../Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md) made this swap by setting `ATLAS_MODEL` to a local tag, so every call goes local. Phase 10 keeps both instead: `ATLAS_MODEL` stays hosted and `ATLAS_LOCAL_MODEL` names the local tag, so the two can run side by side.

### 5. Local embeddings mean re-indexing

To keep the question itself on the laptop, retrieval needs a local embedding model too, such as `nomic-embed-text` (0.27 GB). Ollama serves it at `/v1/embeddings`. Each embedding model places text on its own map, so vectors from two models can't share an index.

```mermaid
flowchart TD
    D["Orbit docs"] --> X["Embed with text-embedding-3-small"]
    D --> Y["Embed with nomic-embed-text"]
    X --> IX[("Old index")]
    Y --> IY[("New index")]
    Q["Query embedded with nomic-embed-text"] -->|"same model: works"| IY
    Q -.->|"mixed models"| IX
```

Switching embedders means re-embedding every chunk into a new index, such as a second pgvector table ([Day 26](../../Phase_3_RAG/Day_026_pgvector_search/pgvector_search.md)) beside the old one. Then re-run [Day 29](../../Phase_3_RAG/Day_029_retrieval_evaluation/retrieval_evaluation.md)'s recall check on it. In production, the move follows [Day 88](../../Phase_9_Production/Day_088_operating_ai_systems/operating_ai_systems.md)'s no-downtime migration.

> **Watch out:** Different vector lengths fail loudly, but two models with the same length fail silently: the scores look normal and the ranking is garbage. Put the embedding model's name in the index name.

R2 on your laptop is both swaps at once: answers through `base_url`, and the [Day 34](../../Phase_3_RAG/Day_034_capstone_r2_ask/capstone_r2_ask.md) index rebuilt with a local embedder.

## The code

```python
# script_id: day_091_open_weight_local/local_call
# run: needs service (Ollama) · uv add "openai>=3.46,<4"
import os
from openai import OpenAI

# Phase 10's local model: `ollama pull` it first (2.5 GB)
MODEL = os.environ.get("ATLAS_LOCAL_MODEL", "qwen3:4b-instruct-2507-q4_K_M")
BASE_URL = os.environ.get("ATLAS_LOCAL_BASE_URL", "http://localhost:11434/v1/")

# Part of Orbit issue 13; the password, email and phone are fake
ISSUE = """ORB-1002 BrokerAuthError even though the password is correct
Workers can't authenticate against our Redis since we rotated the password.
ORBIT_BROKER_URL=redis://orbit:Tr0ub@dor-FAKE-pw@redis.prod.example.com:6379/0
ALERT_EMAIL=dana.whitfield@example.com
ONCALL_PHONE=+1-555-0134"""

client = OpenAI(
    base_url=BASE_URL,  # the one change: your laptop, not api.openai.com
    api_key="ollama",  # the SDK needs a key; Ollama ignores it
)
resp = client.responses.create(
    model=MODEL,
    input=(
        "Triage this Orbit issue in two lines: the likely cause, "
        "and what the reporter should do first.\n\n" + ISSUE
    ),
)
print(resp.model)
print(resp.output_text)
```

```text
Output pending: filled from a recorded run.
```

Look for the tag on the first line and a two-line triage below it. A good answer spots the `@` inside the password, which breaks the broker URL, and tells the reporter to rotate what they pasted. A 4B model may miss it, which is why [Day 96](../Day_096_evaluating_distilling_small_models/evaluating_distilling_small_models.md) measures small models on your evals.

Cost: $0 in API fees; the model runs on your own hardware.

## Quick check

```toy quiz
{"questions": [
  {"q": "With Ollama running locally, you send the model name \"qwen3:4b-instruct-2507-q4_K_M\" through an OpenAI() client built with no base_url, and get an error saying the model doesn't exist. What's the likely cause?",
   "options": ["The tag isn't pulled yet", "The client still sends the request to api.openai.com, which has no such model", "Ollama needs a real OpenAI key"],
   "answer": 1, "why": "The model name and the server address travel together: set base_url to the local server as well."},
  {"q": "A team switches its RAG app to a local embedding model with the same vector length, keeps the old index, and sees no errors. Search results are now poor. Why?",
   "options": ["Local embedding models are always weaker", "The query and the stored chunks were embedded by different models, so their scores mean nothing", "The index needs a vacuum"],
   "answer": 1, "why": "Each embedding model has its own map. A new embedder means re-embedding every chunk into a new index."},
  {"q": "A chat app chains turns with previous_response_id. Pointed at a local Ollama server, its follow-up questions lose the earlier conversation. What's the fix?",
   "options": ["Re-send the conversation history with each request", "Use a bigger local model", "Raise max_output_tokens"],
   "answer": 0, "why": "Ollama keeps no conversation state on the server, so the client must carry the history."}
]}
```

<details><summary>Go deeper: other local servers</summary>

Ollama isn't the only server that speaks OpenAI's API. Two others serve `/v1/responses` too, so the same `base_url` swap works:

| Server | Default address | Best for |
|---|---|---|
| llama.cpp's `llama-server` | `127.0.0.1:9931` (not 8080, the old default) | one GGUF file, no Ollama ([Day 92](../Day_092_quantization_hardware/quantization_hardware.md)) |
| vLLM's `vllm serve` | `localhost:8000/v1` | many users on an NVIDIA GPU ([Day 93](../Day_093_vllm_serving/vllm_serving.md)) |

Keep the base URL and model name in config (`ATLAS_LOCAL_BASE_URL`, `ATLAS_LOCAL_MODEL`), so moving between them is an environment change, not a code change.

</details>

## Next

You know that a 4B model fits in 2.5 GB, but not why, or what the `q4_K_M` in its tag means; that's [Day 92: Quantization & Hardware Sizing](../Day_092_quantization_hardware/quantization_hardware.md).
