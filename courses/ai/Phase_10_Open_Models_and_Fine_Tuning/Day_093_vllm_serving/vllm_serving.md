# Serving Open Models with vLLM (elective)

A GPU bills by the hour, and one request at a time leaves most of it idle. The open model you ran on [Day 91](../Day_091_open_weight_local/open_weight_local.md) answers one maintainer well. Serve it to many at once and the same card does far more work, but it beats `gpt-6-luna`'s $0.50 per million output tokens only if you keep it busy.

## The big picture

```mermaid
flowchart TD
    U["Many Atlas requests"] --> Q["Waiting queue"]
    Q -->|"a slot frees up"| S["Scheduler"]
    S -->|"one step: +1 token for each"| G["GPU: the running batch"]
    G -->|"finished answers leave"| R["Replies"]
    G -->|"each request's KV cache"| P["Memory, in small pages"]
    P -->|"free pages cap the batch"| S
```

A **serving engine** loads the model onto a GPU, takes HTTP requests and decides which ones run together. vLLM is the common open-source one, with two main tricks (⚠ verify the details against the current vLLM docs). **Continuous batching** lets a waiting request join the batch the moment another one finishes. **PagedAttention** hands out each request's KV cache (the saved attention work from [Day 5](../../Phase_1_How_LLMs_Work/Day_005_transformers_attention/transformers_attention.md)) in small pages, so memory holds more requests at once. Together they let throughput (total tokens per second) climb as more requests run at once, until memory runs out.

> **Coming from Software Engineering?** PagedAttention is virtual memory for the KV cache: the OS hands out memory in fixed-size pages, so no program needs one big contiguous block.

## How it works

### 1. Static vs continuous batching, by hand

A GPU makes tokens in **steps**: each step gives every running request one more token. Take 3 **slots** (places in the running batch) and six requests that need 50, 200, 100, 150, 50 and 100 tokens.

```mermaid
---
config:
  gantt:
    useWidth: 580
    leftPadding: 90
    displayMode: compact
---
gantt
    title Six requests on 3 slots, in token steps
    dateFormat x
    axisFormat %-L
    tickInterval 50millisecond
    section Static
    R1 :s1, 0, 50
    R2 :s2, 0, 200
    R3 :s3, 0, 100
    R4 :s4, 200, 350
    R5 :s5, 200, 250
    R6 :s6, 200, 300
    section Continuous
    R1 :c1, 0, 50
    R2 :c2, 0, 200
    R3 :c3, 0, 100
    R4 :c4, 50, 200
    R5 :c5, 100, 150
    R6 :c6, 150, 250
```

Static batching waits for the slowest request in a round, so R4 can't start until step 200.

| Scheduler | Steps to finish all six | Slot-steps doing work |
|---|---|---|
| Static | 350 | 650 of 1,050 (62%) |
| Continuous | 250 | 650 of 750 (87%) |

Same GPU and same requests: 40% more throughput, from scheduling alone. With nothing waiting, the two are identical.

### 2. Memory sets the batch size

The KV cache grows by one entry per token, so memory, not compute, usually caps how many requests run at once. Take a small model whose cache costs 112 KiB per token, with 8 GiB of GPU memory left after the weights (illustrative):

| How memory is handed out | Tokens held per request | Requests that fit |
|---|---|---|
| Reserve the maximum, 4,096 tokens | 4,096 | 18 |
| Pages on demand, 600 tokens on average | 600 | 124 |

A request that stops at 600 tokens never claims the other 3,496. That's PagedAttention's gain: about 7× more requests in the same memory, so the scheduler has more to batch.

### 3. Start a server

The standard vLLM install needs Linux and an NVIDIA GPU; a Colab T4 works if you pass `--dtype half`, because a T4 has no bfloat16 support. On a Mac, use `llama-server` with your [Day 92](../Day_092_quantization_hardware/quantization_hardware.md) GGUF instead; it batches a fixed number of slots (⚠ verify its slot flag with `llama-server --help`).

```bash
uv venv --python 3.12 --seed && uv pip install vllm --torch-backend=auto
vllm serve Qwen/Qwen3-0.6B --dtype half --api-key "$VLLM_API_KEY"
# OpenAI-compatible, at http://localhost:8000/v1 (llama-server: port 9931)
```

The server speaks the OpenAI API, `/v1/responses` included, so Day 91's `base_url` swap points the same SDK at it. It serves the model under its Hugging Face ID, `Qwen/Qwen3-0.6B`.

> **Watch out:** Never expose the port without `--api-key` and network rules. An open server is free GPU time for strangers.

### 4. Sweep the concurrency

A **concurrency sweep** holds a fixed number of requests **in flight** (sent, not yet answered) and records throughput and p95 latency at each level. Illustrative numbers for a 0.6B model on a T4:

| In flight | Output tokens/s | p95 latency |
|---|---|---|
| 1 | 98 | 2.6 s |
| 4 | 371 | 2.8 s |
| 16 | 1,262 | 3.3 s |
| 32 | 1,655 | 5.0 s |

Throughput climbs almost 4× from 1 to 4, because one step for four requests costs barely more than for one. From 16 to 32 it gains only 30% while p95 jumps: that's the **knee**, where extra requests mostly queue. This closed-loop sweep measures what the engine can do; [Day 90](../../Phase_9_Production/Day_090_capstone_r5_launch/capstone_r5_launch.md)'s open-loop load test checks what real arrivals wait for.

### 5. Self-hosting vs API: the cost math

An API bills per token; a GPU bills per hour, busy or idle. To compare them, turn the hourly price into dollars per million output tokens:

`$ per 1M tokens = GPU $ per hour ÷ (tokens/s × 3,600 × utilization) × 1,000,000`

**Utilization** is the share of paid GPU time doing useful work. With a GPU at $1.00 an hour (illustrative, not a quote) and 1,262 tokens/s from the sweep:

| Utilization | Self-hosted, per 1M output tokens | `gpt-6-luna`, per 1M output tokens |
|---|---|---|
| 100% | $0.22 | $0.50 |
| 50% | $0.44 | $0.50 |
| 10% | $2.20 | $0.50 |

API price as of 2026-11; [verify](https://developers.openai.com/api/docs/pricing). An always-on GPU costs $24 a day, so it breaks even at $24 ÷ $0.50 per million = 48M output tokens a day. Below that, the API is cheaper.

## When to use it

| Situation | Choose |
|---|---|
| Spiky or low volume, like most internal tools | The API: idle GPUs are pure cost |
| Data may not leave your network | Self-host: the rule overrides the cost table |
| Steady volume above break-even, and the open model passes your eval | Self-host with vLLM |

## Try it

```toy capacity
{"title": "How many vLLM servers does Atlas need?",
 "requestsPerDay": {"min": 10000, "max": 1000000, "step": 10000, "initial": 100000},
 "peakFactor": {"min": 1, "max": 10, "step": 0.5, "initial": 1},
 "latencyMs": {"min": 1000, "max": 20000, "step": 500, "initial": 6000},
 "perServerConcurrency": 16}
```

Each server runs 16 requests at once, the highest level in step 4 that kept p95 low. At the average rate, one server is plenty. Now set **peak** to 8: the busiest hour needs four servers. Over the day they fill about 11% of their slots (6.9 in flight ÷ 64 slots), and step 5 shows what 10% utilization does to the price.

## The code

```python
# script_id: day_093_vllm_serving/concurrency_sweep
# run: needs GPU · uv add openai
import asyncio
import math
import os
import time
from openai import AsyncOpenAI

BASE_URL = os.environ.get("ATLAS_LOCAL_BASE_URL", "http://localhost:8000/v1")
MODEL = os.environ.get("ATLAS_LOCAL_MODEL", "Qwen/Qwen3-0.6B")
QUESTIONS = [  # four Orbit questions, cycled
    "What are the default values of lease_seconds and heartbeat_seconds?",
    "Which Orbit release fixed the Redis reconnect storm after a failover?",
    "When does Orbit 2.x reach end of life?",
    "What does ORB-1202 mean and how should I fix it?",
]


def p95(values):
    ranked = sorted(values)
    return ranked[math.ceil(0.95 * len(ranked)) - 1]  # nearest rank


async def one_request(client, gate, question):
    async with gate:  # waits while `level` requests are in flight
        start = time.perf_counter()
        resp = await client.responses.create(
            model=MODEL, input=question, max_output_tokens=256)
        return time.perf_counter() - start, resp.usage.output_tokens


async def run_level(client, level):
    gate = asyncio.Semaphore(level)
    count = max(16, 4 * level)
    jobs = [one_request(client, gate, QUESTIONS[i % len(QUESTIONS)])
            for i in range(count)]
    start = time.perf_counter()
    results = await asyncio.gather(*jobs)
    wall = time.perf_counter() - start
    tokens = sum(out for _, out in results)
    latency = p95([seconds for seconds, _ in results])
    print(f"{level:>3} in flight  {tokens / wall:6.0f} tokens/s  "
          f"p95 {latency:5.2f} s")


async def main():
    key = os.environ.get("VLLM_API_KEY", "EMPTY")
    async with AsyncOpenAI(base_url=BASE_URL, api_key=key,
                           max_retries=0) as client:  # retries hide overload
        # warm-up, not printed: the first calls are slow
        await one_request(client, asyncio.Semaphore(1), QUESTIONS[0])
        for level in (1, 4, 16, 32):
            await run_level(client, level)


asyncio.run(main())
```

```text
Output pending: filled from a recorded run.
```

Read it like step 4's table: find the level where tokens/s stops growing and p95 starts climbing, and plan at the level before it. `gather` comes from [Day 37](../../Phase_4_Tools_and_MCP/Day_037_robust_tool_execution/robust_tool_execution.md) and the `Semaphore` cap from [primer A4b](../../Appendix_Primers/A04b_async_python_concurrency.md). Like Day 91, it reads `ATLAS_LOCAL_BASE_URL` and `ATLAS_LOCAL_MODEL`; for `llama-server`, set the URL to `http://localhost:9931/v1`.

Cost: $0 in API fees; the GPU's hourly price is the cost.

## Quick check

```toy quiz
{"questions": [
  {"q": "A vLLM sweep shows output tokens/s rising from 1 to 16 requests in flight, then barely rising at 32 while p95 latency doubles. What happened?",
   "options": ["The GPU's batch is full, so extra requests mostly queue", "The client ran out of network sockets", "The server turned continuous batching off"],
   "answer": 0, "why": "That's the knee: past it, more concurrency adds waiting, not work. Plan capacity at the level before it."},
  {"q": "A serving engine has 3 slots and gets exactly 3 requests, with nothing waiting. How much does continuous batching speed things up over static batching?",
   "options": ["About 40%", "Not at all", "About 3×"],
   "answer": 1, "why": "Continuous batching refills freed slots from a queue. With no queue, both schedulers run the same three requests."},
  {"q": "A self-hosted GPU makes 1M output tokens for $0.22 at full load, but real traffic keeps it 10% busy. What does 1M useful tokens cost?",
   "options": ["$0.022", "$0.22", "$2.20"],
   "answer": 2, "why": "You pay for every hour, busy or idle, so the cost per token divides by utilization: $0.22 ÷ 0.1."}
]}
```

## Next

Fast serving makes an open model cheap at volume, but not better at Atlas's tasks; [Day 94: Should You Fine-Tune? Decision & Data](../Day_094_should_you_finetune/should_you_finetune.md) asks when training it is the fix.
