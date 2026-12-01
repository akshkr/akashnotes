# atlas/api/auth.py: Day 83's API keys and the Principal every route receives.
# Install: uv add "fastapi>=0.162"   No key; SQLite file only.
import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

Plan = Literal["demo", "free", "team", "internal"]     # internal: load tests and release gates (Day 90)
# Day 83's key scopes: the routes a customer's key may call, one per route. They are not Day 74's tool
# scopes (R4's `tracker:label`), which limit what an agent role's token may do: a second, inner layer.
SCOPES: frozenset[str] = frozenset({"ask", "investigate", "triage"})

@dataclass(frozen=True)
class Principal:
    """Who is calling and what they may do. Code below takes this, never the raw key."""
    tenant_id: str
    key_id: str
    plan: Plan
    scopes: frozenset[str]

def hash_key(raw: str) -> str:
    # fine for 256-bit random keys; human passwords need a slow hash (argon2/bcrypt)
    return hashlib.sha256(raw.encode()).hexdigest()

class KeyStore:
    """API keys in SQLite. Raw format atk_<key_id>_<secret>; only the hash is stored."""
    def __init__(self, path: str = "keys.db") -> None:
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:      # closing() closes; `db` commits
            db.execute("CREATE TABLE IF NOT EXISTS keys (key_id TEXT PRIMARY KEY, tenant_id TEXT,"
                       " plan TEXT, scopes TEXT, key_hash TEXT, created REAL, revoked REAL)")

    def issue(self, tenant_id: str, plan: Plan, scopes: set[str]) -> str:
        if unknown := set(scopes) - SCOPES:                  # a typo here would be a key that can't call anything
            raise ValueError(f"unknown scopes {sorted(unknown)}; key scopes are {sorted(SCOPES)}")
        key_id = secrets.token_hex(4)                        # public half: safe in logs
        raw = f"atk_{key_id}_{secrets.token_urlsafe(32)}"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO keys VALUES (?, ?, ?, ?, ?, ?, NULL)",
                       (key_id, tenant_id, plan, " ".join(sorted(scopes)), hash_key(raw), time.time()))
        return raw                                           # the only time anyone sees it

    def lookup(self, raw: str) -> Principal | None:
        parts = raw.split("_", 2)
        if len(parts) != 3 or parts[0] != "atk":
            return None
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT tenant_id, plan, scopes, key_hash FROM keys"
                             " WHERE key_id = ? AND revoked IS NULL", (parts[1],)).fetchone()
        if row is None or not hmac.compare_digest(row[3], hash_key(raw)):
            return None
        return Principal(row[0], parts[1], row[1], frozenset(row[2].split()))

    def revoke(self, key_id: str) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE keys SET revoked = ? WHERE key_id = ?", (time.time(), key_id))

_bearer = HTTPBearer(auto_error=False)

def require_principal(request: Request,
                      creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> Principal:
    store: KeyStore = request.app.state.keys
    principal = store.lookup(creds.credentials) if creds else None
    if principal is None:
        raise HTTPException(401, "invalid or missing API key", headers={"WWW-Authenticate": "Bearer"})
    request.state.principal = principal          # logs/traces get tenant_id + key_id, never the key
    return principal

def require_scope(scope: str):
    """Dependency factory: Depends(require_scope("triage")). An unknown scope fails when the app is built, not per request."""
    if scope not in SCOPES:
        raise ValueError(f"unknown scope {scope!r}; key scopes are {sorted(SCOPES)}")
    def check(p: Annotated[Principal, Depends(require_principal)]) -> Principal:
        if scope not in p.scopes:
            raise HTTPException(403, f"key lacks scope {scope!r}")
        return p
    return check

if __name__ == "__main__":
    import os
    import tempfile
    store = KeyStore(os.path.join(tempfile.mkdtemp(), "keys.db"))
    raw = store.issue("acme", "team", {"ask", "investigate"})
    p = store.lookup(raw)
    print(p)
    store.revoke(p.key_id)
    print("after revoke:", store.lookup(raw))
