# atlas/config.py: every knob in one place (Days 2, 12, 18, 21). Stdlib only, no key needed.
# Env (all optional): ATLAS_MODEL, ATLAS_EFFORT, ORBIT_DATA, ATLAS_LOG_DIR, ATLAS_CONCURRENCY
import os
from dataclasses import dataclass
from pathlib import Path

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")          # cheapest current model (Day 7)
EFFORT = os.environ.get("ATLAS_EFFORT", "low")               # GPT-6 uses "medium" if you send nothing
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
LOG_DIR = Path(os.environ.get("ATLAS_LOG_DIR", "logs"))
CONCURRENCY = int(os.environ.get("ATLAS_CONCURRENCY", "8"))  # Day 22 measures this choice
TASK_TIMEOUT_S = 60.0                                        # per record, re-asks included

# USD per 1M tokens, Standard tier, prompts up to 272K tokens. As of 2026-11,
# verify at https://developers.openai.com/api/docs/pricing
PRICES_PER_1M = {
    "gpt-6-luna":    {"input": 0.10, "cached_input": 0.01, "cache_write_30m": 0.125, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "cached_input": 0.05, "cache_write_30m": 1.25, "output": 5.00},
}
BATCH_DISCOUNT = 0.5          # Batch and Flex bill 50% of Standard (Day 18; verify)


@dataclass(frozen=True)
class Settings:
    model: str
    effort: str


def settings_for(meta: dict, *, model: str | None = None, effort: str | None = None) -> Settings:
    """Day 21: explicit argument > prompt front matter > env/default."""
    return Settings(model or meta.get("model") or MODEL, effort or meta.get("effort") or EFFORT)
