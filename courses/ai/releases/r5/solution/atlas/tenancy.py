# atlas/tenancy.py: Day 83's tenant isolation: scoped keys, visible tenants, a filter-first search.
# Install: uv add "fastapi>=0.162"   Env: ORBIT_DATA (docs/*.md)
import os
import re
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException

from atlas.api.auth import Principal

PUBLIC_TENANT = "public"                     # Orbit's own docs: every tenant may read them
DATA_DIR = Path(os.environ.get("ORBIT_DATA", "datasets/orbit"))

def tenant_key(p: Principal, *parts: str) -> str:
    """The ONE way to build a storage key: t:<tenant>:... Grep for 't:' to find every bypass."""
    return ":".join(["t", p.tenant_id, *parts])

def visible_tenants(p: Principal) -> tuple[str, ...]:
    # demo keys read public docs only; company keys read public docs plus their own
    return (PUBLIC_TENANT,) if p.plan == "demo" else (PUBLIC_TENANT, p.tenant_id)

def assert_owner(p: Principal, owner_tenant: str) -> None:
    if owner_tenant != p.tenant_id:
        # 404, not 403: a 403 confirms the id exists, which leaks another customer's activity
        raise HTTPException(404, "not found")

@dataclass(frozen=True)
class Doc:
    doc_id: str
    tenant: str                              # every row carries its owner
    text: str

TENANT_NOTES = [                             # inline toy data: two customers' private runbooks
    Doc("acme/runbook", "acme", "Acme runbook: we use lease_seconds = 900 for the nightly ETL queue."),
    Doc("zephyr/runbook", "zephyr", "Zephyr runbook: lease_seconds = 120, heartbeat_seconds = 30."),
]

def load_corpus() -> list[Doc]:
    docs = sorted((DATA_DIR / "docs").glob("*.md"))
    return [Doc(f"docs/{p.stem}", PUBLIC_TENANT, p.read_text(encoding="utf-8")) for p in docs] + TENANT_NOTES

def _score(question: str, text: str) -> float:
    # toy keyword overlap, normalised by length; Day 27's hybrid search in real life
    q, words = set(re.findall(r"\w+", question.lower())), re.findall(r"\w+", text.lower())
    return len(q & set(words)) / (1 + len(words)) ** 0.5

def search(corpus: list[Doc], question: str, tenants: tuple[str, ...], k: int = 3) -> list[Doc]:
    allowed = [d for d in corpus if d.tenant in tenants]       # filter FIRST...
    return sorted(allowed, key=lambda d: _score(question, d.text), reverse=True)[:k]   # ...then rank

if __name__ == "__main__":
    corpus = load_corpus()
    zephyr = Principal("zephyr", "k_z", "team", frozenset({"ask"}))
    q = "what lease_seconds do we use?"
    everyone = tuple({d.tenant for d in corpus})
    top = search(corpus, q, everyone)                          # the launch-test bug: no filter
    print("BROKEN, no filter:      ", [d.doc_id for d in top])
    print("BROKEN, filter after k: ", [d.doc_id for d in top if d.tenant in visible_tenants(zephyr)])
    print("FIXED, filter first:    ", [d.doc_id for d in search(corpus, q, visible_tenants(zephyr))])
    try:
        assert_owner(zephyr, owner_tenant="acme")              # zephyr fetches an Acme job id
    except HTTPException as e:
        print("foreign job id ->", e.status_code, e.detail)
