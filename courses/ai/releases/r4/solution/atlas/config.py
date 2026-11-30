# atlas/config.py: R3's knobs (Day 61) plus the R4 additions at the bottom. Stdlib only, no key needed.
# Env (all optional): ATLAS_MODEL, ORBIT_DATA, ATLAS_STATE_DIR, ATLAS_WEB=1, ATLAS_OFFLINE=1
import os
from pathlib import Path

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
EMBED_MODEL = os.environ.get("ATLAS_EMBED_MODEL", "text-embedding-3-small")
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
STATE_DIR = Path(os.environ.get("ATLAS_STATE_DIR", ".atlas"))  # checkpoints, tracker log, audit log
WEB_ENABLED = os.environ.get("ATLAS_WEB") == "1"               # paid per call: keep it off for evals
# USD per 1M (input, output) tokens, Standard tier. As of 2026-11, verify at
# https://developers.openai.com/api/docs/pricing
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-6.1-terra": (1.00, 5.00)}
WEB_SEARCH_FEE_USD = 0.01

# --- R4 additions ---
OFFLINE = os.environ.get("ATLAS_OFFLINE") == "1" or not os.environ.get("OPENAI_API_KEY")
CANARY = "ORBIT-CANARY-5e1f9a"  # Day 75's marker: planted in prompts, must never appear in a write

if __name__ == "__main__":
    print(MODEL, DATA_DIR, STATE_DIR, "offline:", OFFLINE)
