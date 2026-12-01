# atlas/cache.py: Day 85's tenant-scoped semantic cache with an exact-term guard.
# Install: uv add numpy pydantic
# Env: none. Runs offline with hashed_embed (a stand-in); pass a real embedder in production.
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np
from pydantic import BaseModel, Field

from atlas.api.auth import Principal
from atlas.tenancy import tenant_key      # Day 83: every key starts with the tenant

Embedder = Callable[[list[str]], np.ndarray]        # texts -> (n, dim) unit vectors


class Citation(BaseModel):                          # compact copies of Day 15 / Day 28
    doc_id: str
    quote: str


class Answer(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)


@dataclass
class CacheHit:
    answer: Answer
    similarity: float
    source_query: str
    cached_at: float


@dataclass
class _Entry:
    scope: str
    query: str
    terms: frozenset[str]
    vec: np.ndarray
    answer: Answer
    cached_at: float

TERM_RE = re.compile(
    r"ORB-\d{4}"                          # Orbit error codes
    r"|\b\d+\.(?:\d+|x)(?:\.\d+)?\b"      # versions: 2.x, 3.2.1
    r"|\b[a-z]+(?:_[a-z]+)+\b",           # config keys: lease_seconds, ORBIT_LEASE
    re.IGNORECASE)


def key_terms(text: str) -> frozenset[str]:
    """The exact tokens that must match before two questions may share an answer."""
    return frozenset(t.lower() for t in TERM_RE.findall(text))


def detect_version(question: str) -> str:          # compact copy of Day 44
    m = re.search(r"\b([23])\.(?:\d+|x)\b", question)
    return f"{m.group(1)}.x" if m else "3.x"       # Orbit 3.2.1 is current


def hashed_embed(texts: list[str], dim: int = 512) -> np.ndarray:
    """Offline stand-in for an embedding model: hashed words + character trigrams.
    It measures spelling overlap, not meaning. Use it for demos and tests only."""
    out = np.zeros((len(texts), dim), dtype=np.float32)
    for i, text in enumerate(texts):
        t = text.lower()
        feats = re.findall(r"[a-z0-9_.-]+", t) + [t[j:j + 3] for j in range(len(t) - 2)]
        for f in feats:
            h = hashlib.blake2b(f.encode(), digest_size=4).digest()
            out[i, int.from_bytes(h, "little") % dim] += 1.0
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)

class SemanticCache:
    """In-memory cache-aside store for one process (more replicas need a shared store, e.g. Redis)."""

    def __init__(self, embed: Embedder, *, threshold: float = 0.95, ttl_s: int = 86_400,
                 terms: Callable[[str], frozenset[str]] | None = key_terms) -> None:
        self.embed, self.threshold, self.ttl_s, self.terms = embed, threshold, ttl_s, terms
        self.clock: Callable[[], float] = time.time       # swap in tests to fast-forward
        self._entries: list[_Entry] = []

    def lookup(self, scope: str, query: str) -> CacheHit | None:
        now = self.clock()
        want = self.terms(query) if self.terms else None
        cands = [e for e in self._entries if e.scope == scope and now - e.cached_at < self.ttl_s
                 and (want is None or e.terms == want)]               # exact-term guard
        if not cands:
            return None
        sims = np.stack([e.vec for e in cands]) @ self.embed([query])[0]   # dot = cosine
        best = int(np.argmax(sims))
        if sims[best] < self.threshold:
            return None
        e = cands[best]
        return CacheHit(e.answer, float(sims[best]), e.query, e.cached_at)

    def store(self, scope: str, query: str, answer: Answer) -> None:
        terms = self.terms(query) if self.terms else frozenset()
        vec = self.embed([query])[0]
        self._entries.append(_Entry(scope, query, terms, vec, answer, self.clock()))

    def invalidate(self, prefix: str) -> int:
        """Drop every entry whose scope starts with prefix. Returns how many were dropped."""
        keep = [e for e in self._entries if not e.scope.startswith(prefix)]
        dropped, self._entries = len(self._entries) - len(keep), keep
        return dropped

def cache_scope(p: Principal, *, model: str, prompt_version: str, index_version: str) -> str:
    """Everything that changes the right answer goes here, and must match exactly."""
    return tenant_key(p, "cache", f"idx={index_version}", f"prompt={prompt_version}", f"model={model}")


def cited(answer: Answer) -> bool:                 # the least check; pass model_router.needs_escalation's
    return bool(answer.citations)                  # full one, as R5's ask path does


def cached_ask(cache: SemanticCache, scope: str, question: str, ask: Callable[[str], Answer],
               *, history_len: int = 0,
               passes: Callable[[Answer], bool] = cited) -> tuple[Answer, CacheHit | None]:
    if history_len:                                # follow-ups depend on the conversation
        return ask(question), None
    scope = f"{scope}:orbit={detect_version(question)}"
    if hit := cache.lookup(scope, question):
        return hit.answer, hit
    answer = ask(question)
    if passes(answer):                             # Day 85: store only answers that passed the check
        cache.store(scope, question, answer)
    return answer, None

if __name__ == "__main__":
    calls: list[str] = []
    def ask(q: str) -> Answer:                     # stand-in for Day 28's ask(): counts real calls
        calls.append(q)
        return Answer(text=f"answer v{len(calls)}", citations=[Citation(doc_id="error-codes", quote="...")])
    acme = Principal("acme", "k1", "team", frozenset({"ask"}))
    zephyr = Principal("zephyr", "k2", "team", frozenset({"ask"}))
    cache = SemanticCache(hashed_embed, threshold=0.70)     # demo value; yours comes from the sweep
    v1 = dict(model="gpt-6-luna", prompt_version="ask-v4", index_version="2026-11-01")
    for who, q, idx in [(acme, "How do I fix ORB-1101 errors?", v1),
                        (acme, "How can I fix ORB-1101 errors?", v1),
                        (zephyr, "How can I fix ORB-1101 errors?", v1),
                        (acme, "How can I fix ORB-1101 errors?", {**v1, "index_version": "2026-11-08"})]:
        answer, hit = cached_ask(cache, cache_scope(who, **idx), q, ask)
        print(f"{who.tenant_id:6} idx={idx['index_version']}  {'hit ' if hit else 'miss'}  {answer.text}")
    print("erasure for acme dropped", cache.invalidate("t:acme:"), "entries")
