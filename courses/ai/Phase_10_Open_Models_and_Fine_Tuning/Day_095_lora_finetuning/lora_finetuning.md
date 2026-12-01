# Hands-On LoRA Fine-Tuning

Retraining every weight of a 4B model needs at least 32 GB of GPU memory. A free Colab T4 has 16 GB, and you only want to teach the model one habit: an Orbit issue in, its triage labels out, learned from [Day 94](../../Phase_10_Open_Models_and_Fine_Tuning/Day_094_should_you_finetune/should_you_finetune.md)'s 145 examples.

## The big picture

```mermaid
flowchart TD
    D["Day 94: 145 issues with their labels"] --> T["Trainer on a Colab GPU"]
    B["Base model: 4 billion numbers, 4-bit, frozen"] -->|"read only"| T
    T -->|"updates"| A["Adapter: 33 million numbers"]
    A -->|"saved alone"| F["Adapter file, about 130 MB"]
    F -->|"merge + export"| O["One GGUF file for Ollama"]
```

**LoRA** (low-rank adaptation) keeps the base model **frozen**, never updated, and trains a small set of extra numbers beside some of its layers. That set is the **adapter**: a file of about 130 MB, useless without the exact base it was trained on. **QLoRA** is LoRA on a base loaded in 4-bit, so the frozen part fits in a quarter of the memory. Loss, gradients, learning rate and VRAM are in primer [A11b](../../Appendix_Primers/A11b_training_vocabulary.md).

> **Coming from Software Engineering?** An adapter is a patch over a frozen library: the library is never edited, the patch is small, and you can swap one patch for another. Version it with the exact base it applies to.

## How it works

### 1. Count the parameters by hand

A layer's weights form a grid of numbers, a matrix. Take one of Qwen3-4B's matrices, `gate_proj`: 2,560 numbers go in and 9,728 come out (sizes from its `config.json`, ⚠ verify). LoRA trains two thin matrices beside it, A and B, whose shared width is the **rank**, `r`.

| What trains | Shape | Numbers |
|---|---|---|
| Full fine-tune: the whole matrix | 2,560 × 9,728 | 24,903,680 |
| LoRA A, with r = 16 | 2,560 × 16 | 40,960 |
| LoRA B | 16 × 9,728 | 155,648 |
| LoRA total | A + B | 196,608 (0.79%) |

Do the same sum for all seven matrices in each of the model's 36 layers and you get 33,030,144 trainable numbers, about 0.8% of the model. That's about 130 MB: 33 million numbers at 4 bytes each, since adapters are usually saved in float32 (⚠ verify with `du -sh atlas-triage-lora` after your run). The 16-bit base is 8 GB.

### 2. Attach an adapter

The base is `unsloth/Qwen3-4B-Instruct-2507`, Unsloth's copy of `Qwen/Qwen3-4B-Instruct-2507`: the model behind [Day 91](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md)'s `qwen3:4b-instruct-2507-q4_K_M`. Load it in 4-bit, so its frozen numbers take about 2 GB instead of 8 ([Day 92](../../Phase_10_Open_Models_and_Fine_Tuning/Day_092_quantization_hardware/quantization_hardware.md)). Then attach an adapter to the seven `target_modules`: four attention matrices (`q_proj`, `k_proj`, `v_proj`, `o_proj`) and three feed-forward ones (`gate_proj`, `up_proj`, `down_proj`).

```mermaid
flowchart TD
    X["Input: 2,560 numbers"] --> W["gate_proj: frozen, 4-bit"]
    X --> A["A: shrink to 16 (trains)"]
    A --> B["B: grow to 9,728 (trains)"]
    W --> S(("add"))
    B -->|"scaled by lora_alpha / r"| S
    S --> Y["Output: 9,728 numbers"]
```

B starts at zero, so before the first step the patched model answers exactly like the base. Training only ever changes the side path.

### 3. The hyperparameters that matter

A **hyperparameter** is a setting you choose before training; the model doesn't learn it. Start from these values and change one at a time.

| Knob | Today | Too low | Too high |
|---|---|---|---|
| `r` | 16 | can't learn harder tasks | bigger adapter, more memory, overfits small data |
| `lora_alpha` | 16 (= r) | the correction is too weak | acts like a learning rate that's too high |
| `learning_rate` | 2e-4 | the loss barely moves | the loss jumps or turns `nan` |
| `max_steps` | 60 | stops before the habit forms | memorizes the examples |
| batch × accumulation | 2 × 4 = 8 | a noisy, jumpy loss | `CUDA out of memory` |

**Gradient accumulation** adds up the gradients of 4 small batches before one update. Eight examples count per step, but only 2 sit in GPU memory at once.

### 4. The run and its loss curve

Each step feeds the model 8 examples, measures how wrong its next-token guesses were (the loss) and updates only A and B. Sixty steps see 480 examples, about three passes over the 145, in roughly 10 minutes on a T4 (illustrative).

| Step | Train loss | Reading |
|---|---|---|
| 1 | 1.85 | starts high: the base doesn't know Orbit's labels |
| 10 | 0.92 | falling fast: it's learning the label format |
| 30 | 0.41 | slowing down |
| 60 | 0.33 | flat: little left to learn from this data |

These values are illustrative; yours will differ. The shape to want is a fast drop that flattens out.

> **Watch out:** A train loss heading for 0 on 145 examples means the model is memorizing them. Only loss on held-out examples shows it: keep about 15 of them back and pass them as `eval_dataset` (⚠ verify the eval settings for your TRL version).

## The code

Run this in a Colab notebook with a GPU runtime. Use the install cell from one of Unsloth's free notebooks (linked from the [Unsloth README](https://raw.githubusercontent.com/unslothai/unsloth/main/README.md)) unchanged: it pins its own library versions, and `pip install -U` on top can break it. Save Day 94's 145 examples as `data/triage_train.jsonl`, one `{"messages": [...]}` object per line (drop the `id`), and upload it.

```python
# script_id: day_095_lora_finetuning/train_adapter
# run: needs GPU · Colab T4; the Unsloth notebook's own install cell
from unsloth import FastLanguageModel  # import first: it patches trl
from datasets import load_dataset  # ⚠ verify: not in the course facts pack
from trl import SFTConfig, SFTTrainer

BASE = "unsloth/Qwen3-4B-Instruct-2507"
MODULES = ["q_proj", "k_proj", "v_proj", "o_proj",
           "gate_proj", "up_proj", "down_proj"]

# 1. The frozen base, loaded in 4-bit
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=BASE, max_seq_length=2048, load_in_4bit=True)

# 2. The adapter: rank 16 on seven matrices per layer
model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=16, lora_dropout=0,
    target_modules=MODULES,
    use_gradient_checkpointing="unsloth", random_state=3407)

# 3. Day 94's examples: one {"messages": [...]} chat per line
ds = load_dataset("json", data_files="data/triage_train.jsonl",
                  split="train")

# 4. Sixty updates of 8 examples each (2 per batch x 4 accumulated)
config = SFTConfig(
    output_dir="outputs", max_length=2048,
    per_device_train_batch_size=2, gradient_accumulation_steps=4,
    max_steps=60, learning_rate=2e-4, warmup_steps=5,
    optim="adamw_8bit", logging_steps=1, report_to="none")
trainer = SFTTrainer(
    model=model, processing_class=tokenizer,  # not tokenizer=
    train_dataset=ds, args=config)
trainer.train()  # logs the train loss every step

# 5. Keep the adapter, then export one file for Ollama
model.save_pretrained("atlas-triage-lora")  # ⚠ verify: adapter only
model.save_pretrained_gguf(
    "gguf_out", tokenizer, quantization_method="q4_k_m")
```

```text
Output pending: filled from a recorded run.
```

Look for a loss column that falls fast and then flattens, as in step 4, and an `atlas-triage-lora` folder of about 130 MB (⚠ verify with `du -sh`). The last line merges the adapter into the base and writes a Q4_K_M GGUF file, which Ollama runs on your laptop ([Day 91](../../Phase_10_Open_Models_and_Fine_Tuning/Day_091_open_weight_local/open_weight_local.md)).

Cost: $0 on a free Colab GPU (typically a T4) when one is available; quotas vary (as of 2026-11, ⚠ verify in Colab).

## Quick check

```toy quiz
{"questions": [
  {"q": "A LoRA run on 145 examples shows a train loss of 0.01 by the end. What's the likely story?",
   "options": ["The fine-tune is near perfect", "The model has memorized the examples; check the loss on held-out data", "The learning rate is too low"],
   "answer": 1, "why": "A train loss near 0 on so few examples means memorizing. Only held-out loss shows whether it learned the habit."},
  {"q": "A full fine-tune of a 4B model runs out of memory on a 16 GB GPU. What's the usual fix?",
   "options": ["Freeze the base in 4-bit and train a LoRA adapter (QLoRA)", "Raise the batch size so it finishes faster", "Train for fewer steps"],
   "answer": 0, "why": "A full fine-tune stores gradients and optimizer state for every weight. QLoRA trains under 1% of the numbers on a 4-bit frozen base."},
  {"q": "You double a LoRA adapter's rank r from 16 to 32. What happens to the adapter file?",
   "options": ["It stays the same size", "It roughly doubles", "It grows to the size of the base model"],
   "answer": 1, "why": "Each pair of thin matrices holds r × (inputs + outputs) numbers, so the count grows in step with r."}
]}
```

<details><summary>Go deeper: merging, and the alpha scale</summary>

**Merging.** A × B has the same shape as the frozen matrix (2,560 × 9,728 for `gate_proj`), so you can add it into the base once. The merged model runs at full speed with no side path, but you lose the swap: the patch is now part of the library. The GGUF export does this before it quantizes.

**Several adapters, one base.** Unmerged, one base can serve many tasks: keep it loaded and switch the 130 MB adapter per task, as you would load a plugin.

**The alpha scale.** The side path's output is multiplied by `lora_alpha / r`. With alpha = r the scale is 1. If you double r and leave alpha alone, the scale halves, so the same learning rate moves the model less. Teams usually start with alpha equal to r or twice r, then tune the learning rate.

**On a Mac.** Unsloth also runs on macOS through MLX, Apple's array library, which is a different code path. Don't expect identical behaviour to the Colab run.

</details>

## Next

A flat loss shows the model learned its examples, not that it labels new issues well; [Day 96: Evaluating, Shipping & Distilling Small Models](../../Phase_10_Open_Models_and_Fine_Tuning/Day_096_evaluating_distilling_small_models/evaluating_distilling_small_models.md) scores it on the eval issues.
