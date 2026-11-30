# scripts/seed_tenants.py: create the four staging tenants and their API keys.
# Run: uv run python -m scripts.seed_tenants   Env: ATLAS_STATE_DIR (where keys.db lives)
# Raw keys go ONCE into a 0600 file; only key ids are printed, so keys never reach logs.
from __future__ import annotations

import json
import os
from pathlib import Path

from atlas.api.auth import KeyStore

TENANTS = {   # tenant -> (plan, scopes); limits per plan come from Day 83's PLANS
    "orbit-maintainers": ("team", {"ask", "investigate", "triage"}),
    "acme": ("free", {"ask", "investigate"}),
    "zephyr": ("free", {"ask", "investigate"}),
    "demo": ("demo", {"ask"}),
}


def seed_tenants(store: KeyStore) -> dict[str, str]:
    """Issue one key per tenant and return tenant -> raw key (shown nowhere else, ever)."""
    return {tenant: store.issue(tenant, plan, scopes) for tenant, (plan, scopes) in TENANTS.items()}


if __name__ == "__main__":
    state = Path(os.environ.get("ATLAS_STATE_DIR", ".atlas"))
    state.mkdir(parents=True, exist_ok=True)
    out = state / "staging_keys.json"
    keys = seed_tenants(KeyStore(str(state / "keys.db")))
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)    # owner-only, like an SSH key
    with os.fdopen(fd, "w") as f:
        json.dump(keys, f)
    for tenant, raw in keys.items():
        print(f"{tenant:18} key_id={raw.split('_')[1]}")
    print(f"raw keys -> {out} (mode 600): copy them to your secret store, then delete the file")
