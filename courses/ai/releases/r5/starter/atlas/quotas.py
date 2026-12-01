# atlas/quotas.py: Day 83's plans, rate limits, daily token quotas and stream slots.
# Install: uv add "redis>=8.1" tiktoken   (tests/demos: uv add "fakeredis[lua]": the quota runs a Lua script)
# Env: ATLAS_REDIS_URL (default redis://localhost:6379/0; "fake://" = in-process fakeredis, no Docker).
# Services: Redis 7+ (EXPIRE ... NX), e.g. the redis:8 compose.yaml from Day 78.
# Redis 6 rejects nx= ("wrong number of arguments for 'expire'"): drop nx=True there; re-setting the TTL is harmless.
import os
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import tiktoken
from redis.asyncio import Redis

from atlas.api.auth import Plan, Principal
from atlas.tenancy import tenant_key

REDIS_URL = os.environ.get("ATLAS_REDIS_URL", "redis://localhost:6379/0")
_enc = tiktoken.get_encoding("o200k_base")

def count_tokens(text: str) -> int:          # compact copy of Day 4: approximate for GPT-6 models
    return len(_enc.encode(text))

def get_redis(url: str = REDIS_URL) -> Redis:
    """Async client: these calls run on every request, so they mustn't block the event loop."""
    if url.startswith("fake://"):
        import fakeredis
        return fakeredis.FakeAsyncRedis(decode_responses=True)    # fresh in-process store
    return Redis.from_url(url, decode_responses=True)

@dataclass(frozen=True)
class PlanLimits:
    rpm: int                  # requests per minute, per tenant
    tokens_per_day: int       # input + output, per tenant, per UTC day
    max_input_tokens: int     # one question
    max_output_tokens: int    # clamp; reasoning tokens count against it too
    max_streams: int          # concurrent SSE streams
    effort: str               # reasoning-effort ceiling for the plan

PLANS: dict[Plan, PlanLimits] = {             # illustrative: derive yours from cost per tenant
    "demo": PlanLimits(10, 50_000, 500, 300, 1, "none"),
    "free": PlanLimits(60, 200_000, 2_000, 800, 2, "low"),
    "team": PlanLimits(300, 2_000_000, 8_000, 2_000, 3, "medium"),
    "internal": PlanLimits(6_000, 50_000_000, 2_000, 800, 50, "low"),   # load tests + release gates only (Day 90)
}

Code = Literal["rate_limited", "quota_exceeded", "too_many_streams", "input_too_large"]

class QuotaExceeded(Exception):
    def __init__(self, code: Code, retry_after_s: int = 0) -> None:
        super().__init__(code)
        self.code, self.retry_after_s = code, retry_after_s

@dataclass(frozen=True)
class Decision:
    allowed: bool
    remaining: int
    retry_after_s: int        # integer SECONDS until the window resets, never a timestamp

class RateLimiter:
    """Fixed window: one counter per (key, clock minute), shared by every replica."""
    def __init__(self, redis: Redis) -> None:
        self.r = redis

    async def hit(self, key: str, limit: int, window_s: int = 60) -> Decision:
        now = int(time.time())
        bucket = f"{key}:{now // window_s}"
        async with self.r.pipeline(transaction=True) as pipe:     # MULTI/EXEC: both or neither
            pipe.incr(bucket)
            pipe.expire(bucket, window_s, nx=True)                # TTL set once, by the first hit
            count, _ = await pipe.execute()
        if count > limit:
            return Decision(False, 0, window_s - now % window_s)
        return Decision(True, limit - count, 0)

@dataclass(frozen=True)
class Reservation:
    key: str
    reserved: int

def _day_key(p: Principal) -> str:
    return tenant_key(p, "tokens", datetime.now(UTC).strftime("%Y-%m-%d"))

def _seconds_to_utc_midnight() -> int:
    now = datetime.now(UTC)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((midnight - now).total_seconds()) + 1

# Day 83's reserve: check and add as one step. Redis runs a script with nothing in between, so two
# replicas can't both read 1,210 and both add 700 past a 2,000 limit. Returns -1 when it would overflow.
RESERVE = """
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
if used + tonumber(ARGV[1]) > tonumber(ARGV[2]) then return -1 end
local total = redis.call('INCRBY', KEYS[1], ARGV[1])
redis.call('EXPIRE', KEYS[1], ARGV[3])
return total
"""

class TokenQuota:
    """Daily token budget per tenant: reserve the worst case, settle to real usage."""
    def __init__(self, redis: Redis) -> None:
        self.r = redis

    async def reserve(self, p: Principal, est: int) -> Reservation:
        key = _day_key(p)                                # day keys expire 2 days after their last reserve
        if await self.r.eval(RESERVE, 1, key, est, PLANS[p.plan].tokens_per_day, 2 * 86_400) == -1:
            raise QuotaExceeded("quota_exceeded", _seconds_to_utc_midnight())   # refused: nothing added
        return Reservation(key, est)

    async def settle(self, res: Reservation, actual: int) -> None:
        if actual != res.reserved:
            await self.r.incrby(res.key, actual - res.reserved)

    async def remaining(self, p: Principal) -> int:
        return PLANS[p.plan].tokens_per_day - int(await self.r.get(_day_key(p)) or 0)

    async def acquire_stream(self, p: Principal) -> str:
        key = tenant_key(p, "streams")
        n = await self.r.incr(key)
        await self.r.expire(key, 300)                    # > the longest stream deadline
        if n > PLANS[p.plan].max_streams:
            await self.r.decr(key)
            raise QuotaExceeded("too_many_streams", retry_after_s=5)
        return key

    async def release_stream(self, key: str) -> None:
        if await self.r.decr(key) < 0:                   # key expired mid-stream: don't go negative
            await self.r.set(key, 0)

    @asynccontextmanager
    async def stream_slot(self, p: Principal):
        """For workers and WebSockets. HTTP routes acquire in a dependency instead (pipeline.reserve_stream)."""
        key = await self.acquire_stream(p)
        try:
            yield
        finally:
            await self.release_stream(key)
