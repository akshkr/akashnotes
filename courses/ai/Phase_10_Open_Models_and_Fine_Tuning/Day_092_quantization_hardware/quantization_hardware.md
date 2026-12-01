# Quantization & Hardware Sizing

A 4B model at full 16-bit precision needs 8 GB for its weights alone. That's all of an 8 GB laptop
before the OS starts. Ollama's `qwen3:4b-instruct-2507-q4_K_M` is the same model in 2.5 GB, but only your
eval on the 30 gold Orbit issues can say whether it still extracts them well.

## The big picture

```mermaid
flowchart TB
    W["16-bit weights: 8 GB"] -->|"round each to fewer bits"| Q["Q4_K_M file: 2.5 GB"]
    Q -->|"sizing rule"| F{"Fits your memory?"}
    Q -->|"your eval"| E{"Still good enough?"}
    F -->|"yes"| S["Ship it"]
    E -->|"yes"| S
```

A model is billions of numbers called **weights**
([primer A11b](../../Appendix_Primers/A11b_training_vocabulary.md)). **Quantization** stores each one in fewer
bits by rounding it to the nearest of a few allowed values. The **quant level** is the name of the rounding
recipe, like `Q4_K_M`. Fewer bits mean a smaller file that fits more machines, and a quality cost you
measure.

> **Coming from Software Engineering?** It's the JPEG quality slider for model weights: the first steps down
> are nearly free, and push too far and artefacts appear.

## How it works

### 1. Round the weights

Take four weights, `0.91, -0.53, 0.12, -0.07`. The largest, 0.91, sets the step size. 8 bits allow whole
steps from −127 to 127, so one step is 0.91 ÷ 127 ≈ 0.0072. 4 bits allow only −7 to 7 (the same reach either side of zero),
so one step is 0.91 ÷ 7 = 0.13. Divide each weight by the step, round to a whole number, multiply back:

| Weight | 8-bit: steps of 0.0072 | 4-bit: steps of 0.13 |
|---|---|---|
| 0.91 | 127 steps → 0.91 | 7 steps → 0.91 |
| -0.53 | -74 steps → -0.53 | -4 steps → -0.52 |
| 0.12 | 17 steps → 0.12 | 1 step → 0.13 |
| -0.07 | -10 steps → -0.07 | -1 step → -0.13 |

At 8 bits, every weight survives to two decimals. At 4 bits, -0.07 became -0.13, nearly double: small
weights suffer most, because the largest one sets the step. The step itself is stored too, once per small
block of weights.

### 2. Read a GGUF name

**GGUF** is the one-file model format that Ollama and llama.cpp (an open-source engine that runs models) use: weights, tokenizer and settings
together. The file name tells you what's inside:

```text
Qwen3-4B-Instruct-2507-Q4_K_M.gguf
│     │  │        │    │  │ └─ M: medium mix
│     │  │        │    │  └─── K: K-quant scheme
│     │  │        │    └────── Q4: about 4 bits
│     │  │        └─────────── release tag
│     │  └──────────────────── follows instructions
│     └─────────────────────── 4B parameters
└───────────────────────────── model family
```

The Ollama tag `qwen3:4b-instruct-2507-q4_K_M` says the same in lowercase. A K-quant gives each small block of
weights its own step. The S, M and L mixes give the model's most sensitive parts more bits, trading a
little size for a little quality. On GPU servers you'll meet AWQ and GPTQ
instead, 4-bit formats that vLLM loads ([Day 93](../../Phase_10_Open_Models_and_Fine_Tuning/Day_093_vllm_serving/vllm_serving.md)).

### 3. Size it: parameters × bits ÷ 8, plus overhead

**Bits per weight** is the real average a level stores, the steps included, so `Q4` costs more than 4:

| Level | Bits per weight (about) | The 4B model's weights |
|---|---|---|
| `F16` | 16 | 4 × 16 ÷ 8 = 8.0 GB |
| `Q8_0` | 8.5 | 4 × 8.5 ÷ 8 = 4.25 GB |
| `Q4_K_M` | 4.89 | 4 × 4.89 ÷ 8 = 2.45 GB |

The rule's 2.45 GB is close to Ollama's 2.5 GB download. Bits per weight are from
[llama.cpp's quantize README](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/quantize/README.md)
for one 8B model (⚠ verify); other models differ slightly.

```mermaid
flowchart TB
    W["Weights: 2.45 GB"] --> T["Total: about 4.7 GB"]
    K["KV cache, 8K context: 1.2 GB"] --> T
    R["Runtime: about 1 GB"] --> T
    T --> C{"Under 75% of RAM?"}
    C -->|"8 GB laptop: 6 GB, yes"| F["Runs at full speed"]
    C -->|"no"| X["Swaps to disk or won't load"]
```

The **KV cache** is the attention memory from
[Day 5](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md); it grows with
context, at about 0.15 GB per 1,000 tokens for a 3–8B model (a rule of thumb, ⚠ verify). The runtime's own working memory adds about 1 GB.
Keep a quarter of RAM for the OS and your other apps. On a GPU, the budget is its own memory, **VRAM**.

### 4. Q4 vs Q8 on your eval

A smaller file is a win only if it still does the job. Here the job is
[R1](../../Phase_2_Building_with_LLM_APIs/Day_022_capstone_r1_extractor/capstone_r1_extractor.md): turn each
of [Day 20's](../../Phase_2_Building_with_LLM_APIs/Day_020_first_eval_set/first_eval_set.md) 30 gold issues
into an `IssueRecord`. Run both builds of the same 4B model on that eval:

| Level | Weights | Valid JSON | All fields right |
|---|---|---|---|
| `Q8_0` | 4.25 GB | 97% | 70% |
| `Q4_K_M` | 2.45 GB | 93% | 67% |

*(Illustrative; measure your own.)* With 30 issues, one issue is about 3 points, so each gap here is a single
issue. Write the bar down before you look, such as "ship Q4 if it loses under 5 points".

> **Watch out:** compare two quant levels of one model. Put Llama at Q4 against Qwen at Q8 and you can't tell
> whether the gap comes from the rounding or the model.

### 5. The cliff at Q2

```mermaid
flowchart TB
    Q["Q2_K reply"] --> A["Cut-off JSON"]
    Q --> B["Made-up label: severity 'low'"]
    Q --> C["Valid JSON, invented ORB-1203"]
    A -->|"caught by"| S["Schema check"]
    B -->|"caught by"| S
    C -->|"caught only by"| G["Checking codes against the issue"]
```

`Q2_K` stores about 3.2 bits per weight (same README, ⚠ verify), so it shrinks the 4B model to about 1.6 GB.
Exact strings, like error codes, tend to break first. On this eval, expect valid JSON near 70% and all
fields right near 43% (illustrative). The third failure is the dangerous one: nothing crashes. If Q4 doesn't fit, a smaller model
at Q4 usually beats this one at Q2.

## The code

```python
# script_id: day_092_quantization_hardware/sizing
# run: runs · standard library only

# About these bits per weight, steps included (quantize README, ⚠ verify).
BITS_PER_WEIGHT = {"F16": 16.0, "Q8_0": 8.5, "Q4_K_M": 4.89}

# Parameters in billions (about; ⚠ verify), for three of Day 91's models.
MODELS = {"llama3.2 3B": 3.2, "qwen3 4B": 4.0, "qwen3 8B": 8.2}

KV_GB_PER_1K_TOKENS = 0.15  # rule of thumb for a 3-8B model at 16 bits
RUNTIME_GB = 1.0            # compute buffers and the runtime itself
HEADROOM = 0.75             # leave a quarter of RAM for the OS and apps
CONTEXT_TOKENS = 8192
MACHINES_GB = (8, 16, 32)


def weights_gb(params_b, bits):
    return params_b * bits / 8  # 1B parameters at 8 bits = 1 GB


def memory_gb(params_b, bits):
    kv_cache = CONTEXT_TOKENS / 1000 * KV_GB_PER_1K_TOKENS
    return weights_gb(params_b, bits) + kv_cache + RUNTIME_GB


header = f"{'model':<13}{'level':<8}{'weights':>8}{'total':>7}"
for ram in MACHINES_GB:
    header += f"{str(ram) + ' GB':>7}"
print(header)

for name, params_b in MODELS.items():
    for level, bits in BITS_PER_WEIGHT.items():
        total = memory_gb(params_b, bits)
        row = f"{name:<13}{level:<8}"
        row += f"{weights_gb(params_b, bits):>8.1f}{total:>7.1f}"
        for ram in MACHINES_GB:
            fits = total <= ram * HEADROOM
            row += f"{'yes' if fits else 'no':>7}"
        print(row)
```

```text
model        level    weights  total   8 GB  16 GB  32 GB
llama3.2 3B  F16          6.4    8.6     no    yes    yes
llama3.2 3B  Q8_0         3.4    5.6    yes    yes    yes
llama3.2 3B  Q4_K_M       2.0    4.2    yes    yes    yes
qwen3 4B     F16          8.0   10.2     no    yes    yes
qwen3 4B     Q8_0         4.2    6.5     no    yes    yes
qwen3 4B     Q4_K_M       2.4    4.7    yes    yes    yes
qwen3 8B     F16         16.4   18.6     no     no    yes
qwen3 8B     Q8_0         8.7   10.9     no    yes    yes
qwen3 8B     Q4_K_M       5.0    7.2     no    yes    yes
```

On an 8 GB laptop, the 4B model fits only at Q4, which is why Phase 10 uses that tag. The Q4 weights land
near Day 91's download sizes (2.0, 2.5 and 5.2 GB); a longer context grows only the total.

## Quick check

```toy quiz
{"questions": [
  {"q": "An 8B model is quantized to Q8_0, which stores 8.5 bits per weight. Roughly how much memory do its weights take?",
   "options": ["About 1 GB", "About 8.5 GB", "About 68 GB"],
   "answer": 1, "why": "Parameters × bits ÷ 8: 8 × 8.5 ÷ 8 = 8.5 GB. The KV cache and about 1 GB of runtime come on top."},
  {"q": "A 2-bit (Q2_K) build of a local model returns JSON that passes the schema check, yet the extraction eval scores it well below the 4-bit build. What's the likely cause?",
   "options": ["It writes valid JSON with wrong facts, such as error codes the issue never mentions", "The schema check is broken", "The eval's gold answers are wrong"],
   "answer": 0, "why": "At about 3 bits per weight, exact strings tend to break first. A schema checks the shape, not the facts, so only a field-level eval or a check against the input catches invented codes."},
  {"q": "Llama 3B at Q4 scores 6 points below Qwen 4B at Q8 on your eval. What can you conclude about Q4?",
   "options": ["Q4 costs about 6 points", "Q8 is always worth its extra memory", "Nothing yet: the models differ too, so compare two levels of one model"],
   "answer": 2, "why": "Two things changed at once, the model and the rounding. Hold the model fixed and change only the quant level to see what rounding costs."}
]}
```

<details><summary>Go deeper: make your own quant with llama.cpp</summary>

You need your own GGUF when Ollama doesn't carry the model or the level, or for your own fine-tune
([Day 95](../../Phase_10_Open_Models_and_Fine_Tuning/Day_095_lora_finetuning/lora_finetuning.md)).
llama.cpp ships the converter, the quantizer and a server. Start from a model folder downloaded from
Hugging Face, such as `Qwen/Qwen3-4B-Instruct-2507` (Apache-2.0, ⚠ verify):

```bash
brew install llama.cpp          # or: winget install llama.cpp
# The converter is a script at the root of the llama.cpp repo (clone it first)
python convert_hf_to_gguf.py ./Qwen3-4B-Instruct-2507 \
    --outfile qwen3-4b-bf16.gguf --outtype bf16
llama-quantize qwen3-4b-bf16.gguf qwen3-4b-Q4_K_M.gguf Q4_K_M
llama-server -m qwen3-4b-Q4_K_M.gguf --port 8080
```

Quantize from the 16-bit `bf16` file, never from another quant: rounding twice adds both errors. `llama-server`
listens on port 9931 unless you pass `--port`, and serves an OpenAI-compatible `/v1` API, so Day 91's
`base_url` swap works against it. The converter's Python dependencies come from the repo's requirements
files (⚠ verify the install step in the README). Newer builds also ship a single `llama` app
(`llama serve`, `llama cli`); the hyphenated tools above still work. The rounding algorithms themselves are beyond this course.

</details>

## Next

A sized model serves one person on a laptop; serving many users at once is
[Day 93: Serving Open Models with vLLM (elective)](../../Phase_10_Open_Models_and_Fine_Tuning/Day_093_vllm_serving/vllm_serving.md).
