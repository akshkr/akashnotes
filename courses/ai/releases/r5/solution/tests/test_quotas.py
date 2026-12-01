# tests/test_quotas.py: Day 83's daily token quota. The reserve is one Lua script, so a burst never passes
# the limit and a refused call adds nothing. fakeredis runs the script (fakeredis[lua]); no Redis needed.
import asyncio

import fakeredis

from atlas.api.auth import Principal
from atlas.quotas import PLANS, QuotaExceeded, TokenQuota

DEMO = Principal("demo", "k1", "demo", frozenset({"ask"}))


def test_reserve_never_passes_the_limit_and_settle_returns_the_rest():
    async def run() -> None:
        redis = fakeredis.FakeAsyncRedis(decode_responses=True)
        quota, limit = TokenQuota(redis), PLANS["demo"].tokens_per_day          # 50,000
        results = await asyncio.gather(*(quota.reserve(DEMO, 700) for _ in range(100)), return_exceptions=True)
        ok = [r for r in results if not isinstance(r, BaseException)]
        refused = [r for r in results if isinstance(r, QuotaExceeded)]
        assert len(ok) == limit // 700 and len(refused) == 100 - len(ok)       # 71 fit, 29 refused
        assert refused[0].code == "quota_exceeded" and refused[0].retry_after_s > 0
        assert await quota.remaining(DEMO) == limit - 71 * 700                  # refusals added nothing
        assert 0 < await redis.ttl(ok[0].key) <= 2 * 86_400
        await quota.settle(ok[0], 450)                                          # used 450 of 700
        assert await quota.remaining(DEMO) == limit - 71 * 700 + 250
    asyncio.run(run())
