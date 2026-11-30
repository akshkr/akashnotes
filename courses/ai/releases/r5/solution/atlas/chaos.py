# atlas/chaos.py: a fault switch for staging drills. build_deps never installs it in prod.
# Stdlib + atlas. The switch is one field in Day 88's audited override hash, so drills leave a trail.
from __future__ import annotations

import time
from typing import Any

from atlas.ops import OVERRIDES_KEY, set_override
from atlas.resilience import FaultInjector

CHAOS_FIELD = "chaos_down"                 # comma-separated model ids that should fail like an outage


class ChaosClient:
    """Wraps any client with .responses.create; models named in the override fail with Day 84's fake 503."""

    def __init__(self, inner: Any, redis: Any, *, max_age_s: float = 2.0) -> None:
        self.inner, self.redis, self.max_age_s, self.responses = inner, redis, max_age_s, self
        self._down: set[str] = set()
        self._read_at = float("-inf")

    def down(self) -> set[str]:
        if time.monotonic() - self._read_at >= self.max_age_s:   # one Redis read per 2 s, like Day 88's levers
            try:
                raw = self.redis.hgetall(OVERRIDES_KEY).get(CHAOS_FIELD, "")
                self._down = {m for m in raw.split(",") if m}
            except Exception:                                    # a broken ops store never breaks requests
                pass
            self._read_at = time.monotonic()
        return self._down

    async def create(self, *, model: str, **kwargs: Any) -> Any:
        if model in self.down():
            raise FaultInjector({}, down={model}).pick(model)    # retryable 503: breakers and fallbacks react
        return await self.inner.responses.create(model=model, **kwargs)


def set_chaos(redis: Any, models: set[str], *, actor: str, reason: str) -> None:
    """An empty set turns the fault off. Audited, so the postmortem timeline has exact times."""
    set_override(redis, CHAOS_FIELD, ",".join(sorted(models)), actor=actor, reason=reason)
