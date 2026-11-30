# atlas/config.py: every knob in one place (Days 2, 12, 54). Stdlib only, no key needed.
# Env (all optional): ATLAS_MODEL, ATLAS_EMBED_MODEL, ORBIT_DATA, ATLAS_STATE_DIR, ATLAS_WEB=1
import os
from pathlib import Path

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
EMBED_MODEL = os.environ.get("ATLAS_EMBED_MODEL", "text-embedding-3-small")  # Day 50 can use it
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
STATE_DIR = Path(os.environ.get("ATLAS_STATE_DIR", ".atlas"))  # checkpoints, ledger, memory, tracker
WEB_ENABLED = os.environ.get("ATLAS_WEB") == "1"               # paid per call, so off by default

# USD per 1M (input, output) tokens, Standard tier, prompts up to 272K tokens.
# As of 2026-11, verify at https://developers.openai.com/api/docs/pricing
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-6.1-terra": (1.00, 5.00)}
WEB_SEARCH_FEE_USD = 0.01  # $10 per 1k web_search calls, plus content tokens (as of 2026-11, verify)


if __name__ == "__main__":
    print(MODEL, DATA_DIR.resolve(), STATE_DIR, "web:", WEB_ENABLED)
