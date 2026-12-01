# atlas/api/deps.py: the composition root. Every long-lived object is built here, once, at startup.
# Install: uv add "openai>=3.46,<4" "redis>=8.1" "fakeredis[lua]" numpy   Env: see atlas/config.py
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import numpy as np

from atlas.api.auth import KeyStore
from atlas.cache import SemanticCache, hashed_embed
from atlas.chaos import ChaosClient
from atlas.config import Settings
from atlas.flags import ReleaseWatcher
from atlas.jobs import get_redis as get_sync_redis     # Day 78's sync client: Day 88's levers use it
from atlas.model_router import STRONG
from atlas.monitoring import EventLog
from atlas.quotas import RateLimiter, TokenQuota, get_redis   # Day 83's async client
from atlas.resilience import (CircuitBreaker, DocChunk, FakeAsyncClient, FaultInjector, ResilientLLM,
                              RetryPolicy, load_chunks)
from atlas.services import AtlasServices, ParseShim, load_services

INTERACTIVE = RetryPolicy(max_attempts=3, max_wait_s=5.0)    # a person is waiting: fall back sooner


@dataclass
class Deps:
    settings: Settings
    redis: Any                          # async Redis: rate limits, token quotas, stream slots
    ops_redis: Any                      # sync Redis: kill switches and their audit log
    services: AtlasServices
    llms: dict[str, ResilientLLM]       # one pool per routable model; all share `breakers`
    breakers: dict[str, CircuitBreaker]
    cache: SemanticCache
    events: EventLog
    keys: KeyStore
    quotas: TokenQuota
    limiter: RateLimiter
    release: ReleaseWatcher
    chunks: list[DocChunk]              # degraded mode's keyword index (Day 84)
    client: Any = None                  # the real AsyncOpenAI, closed at shutdown

def build_pools(client: Any, models: list[str], *, policy: RetryPolicy = INTERACTIVE
                ) -> tuple[dict[str, ResilientLLM], dict[str, CircuitBreaker]]:
    """Pool m tries m first, then the others. One breaker per model, shared by every pool."""
    pools = {m: ResilientLLM(client, [m, *(x for x in models if x != m)], policy=policy) for m in models}
    breakers = pools[models[0]].breakers
    for pool in pools.values():
        pool.breakers = breakers
    return pools, breakers


def _embedder(settings: Settings):
    if settings.backend == "stub":
        return hashed_embed                         # Day 85's offline stand-in: tests and demos only
    from atlas.index_migration import openai_embed  # Day 88's real embedder (needs a key)
    v = SimpleNamespace(embed_model=settings.embed_model, dims=256)   # small vectors: cache only

    def embed(texts: list[str]) -> np.ndarray:
        vecs = openai_embed(texts, v)
        return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)    # the cache's dot product = cosine
    return embed


def build_deps(settings: Settings) -> Deps:
    """The composition root: every long-lived object, built once at
    startup by create_app's lifespan."""
    # the model list: default, fallbacks, then the strong one, no repeats
    models = list(dict.fromkeys(
        [settings.model, *settings.fallback_models, STRONG]))
    client = None
    if settings.backend == "reference":
        from openai import AsyncOpenAI
        # ResilientLLM is the ONE retry layer, so the SDK never retries
        client = AsyncOpenAI(timeout=30.0, max_retries=0)
    ops_redis = get_sync_redis(settings.redis_url)   # Day 88's levers
    if client is not None:
        inner = ParseShim(client)
    else:                                   # the stub backend: no key
        inner = FakeAsyncClient(FaultInjector({}))
    if settings.env != "prod":              # Day 90: staging can fail
        inner = ChaosClient(inner, ops_redis)
    pools, breakers = build_pools(inner, models)
    redis = get_redis(settings.redis_url)   # Day 83's quotas
    state = settings.state_dir
    state.mkdir(parents=True, exist_ok=True)
    return Deps(
        settings=settings, redis=redis, ops_redis=ops_redis,
        services=load_services(settings),
        llms=pools, breakers=breakers,
        cache=SemanticCache(_embedder(settings),
                            threshold=settings.cache_threshold),
        events=EventLog(state / "events.db"),
        keys=KeyStore(str(state / "keys.db")),
        quotas=TokenQuota(redis), limiter=RateLimiter(redis),
        release=ReleaseWatcher(settings.release_file),
        chunks=load_chunks(settings.data_dir),
        client=client)
