# atlas/config.py: every R2 knob in one place (Days 12, 22, 23, 26, 31). Stdlib only, no key needed.
# Env (all optional): ATLAS_MODEL, ATLAS_EFFORT, ATLAS_EMBED_MODEL, ORBIT_DATA, DATABASE_URL,
#   ATLAS_INDEX, ATLAS_SNAPSHOT, ATLAS_RERANKER, ATLAS_RETRIEVAL, ATLAS_MAX_OUTPUT_TOKENS
import os
from pathlib import Path

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")              # cheapest current model (Day 7)
EFFORT = os.environ.get("ATLAS_EFFORT", "low")
JUDGE_MODEL = os.environ.get("ATLAS_JUDGE_MODEL", MODEL)           # Day 30
EMBED_MODEL = os.environ.get("ATLAS_EMBED_MODEL", "text-embedding-3-small")   # Day 23
EMBED_DIM = 1536                     # -3-small's default size; the vector(n) column must match it
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://atlas:atlas@localhost:5432/atlas")
INDEX_BACKEND = os.environ.get("ATLAS_INDEX", "pg")                 # "pg" | "memory" (no Docker)
SNAPSHOT_DIR = Path(os.environ.get("ATLAS_SNAPSHOT", "snapshots/public"))
RERANKER = os.environ.get("ATLAS_RERANKER", "cross_encoder")       # | "llm" | "cohere" | "none" (Day 31)
CE_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
COHERE_MODEL = "rerank-v5.0-fast"
RETRIEVAL = os.environ.get("ATLAS_RETRIEVAL", "hybrid")            # "vector" = the "before" baseline
MAX_OUTPUT_TOKENS = int(os.environ.get("ATLAS_MAX_OUTPUT_TOKENS", "25000"))   # reasoning headroom

# USD per 1M tokens, Standard tier. As of 2026-11, verify at https://developers.openai.com/api/docs/pricing
PRICES_PER_1M = {
    "gpt-6-luna":    {"input": 0.10, "cached_input": 0.01, "cache_write_30m": 0.125, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "cached_input": 0.05, "cache_write_30m": 1.25, "output": 5.00},
}
EMBED_PRICES_PER_1M = {"text-embedding-3-small": 0.02, "text-embedding-3-large": 0.13}
