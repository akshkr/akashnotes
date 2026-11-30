# atlas/ops.py: Day 88's operational levers (kill switches), audited, and the on-call CLI.
# Install: uv add redis     Env: REDIS_URL (unset = in-process store, for the demo), ATLAS_OPERATOR
# Services: in real use, Day 78's Redis. Every API replica and every operator must use the same one.
# Run: REDIS_URL=<the API's ATLAS_REDIS_URL> python -m atlas.ops status   (no arguments: a demo transcript)
from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

OVERRIDES_KEY, AUDIT_KEY = "ops:overrides", "ops:audit"
Degraded = Literal["off", "retrieval_only", "queue"]
ALLOWED = {"degraded": {"off", "retrieval_only", "queue"}, "force_fallback": {"1"}, "approval_only": {"1"}}


@dataclass(frozen=True)
class Overrides:
    degraded: Degraded = "off"                      # retrieval_only = cited links, no generation (Day 84)
    force_fallback: bool = False                    # skip the primary model even if its breaker is closed
    disabled_routes: frozenset[str] = frozenset()   # e.g. {"investigate"}
    index_version: str | None = None                # None = whatever the index DB marks active
    tenant_caps: dict[str, int] = field(default_factory=dict)   # temporary tokens-per-hour caps
    approval_only: bool = False                     # every tool side effect waits for a human

    @classmethod
    def from_hash(cls, h: dict[str, str]) -> Overrides:
        caps = {k.removeprefix("tenant_cap:"): int(v) for k, v in h.items() if k.startswith("tenant_cap:")}
        degraded = h.get("degraded", "off")
        return cls(degraded=degraded if degraded in ALLOWED["degraded"] else "off",
                   force_fallback=h.get("force_fallback") == "1",
                   disabled_routes=frozenset(r for r in h.get("disabled_routes", "").split(",") if r),
                   index_version=h.get("index_version") or None,
                   tenant_caps=caps, approval_only=h.get("approval_only") == "1")

class MemoryRedis:
    """In-process stand-in for the six redis-py calls used here (tests, laptops, this demo)."""

    def __init__(self) -> None:
        self.hashes: dict[str, dict[str, str]] = {}
        self.lists: dict[str, list[str]] = {}

    def hset(self, name: str, key: str, value: str) -> int:
        self.hashes.setdefault(name, {})[key] = value
        return 1

    def hdel(self, name: str, *keys: str) -> int:
        return sum(self.hashes.get(name, {}).pop(k, None) is not None for k in keys)

    def hgetall(self, name: str) -> dict[str, str]:
        return dict(self.hashes.get(name, {}))

    def lpush(self, name: str, *values: str) -> int:
        self.lists[name] = [*reversed(values), *self.lists.get(name, [])]
        return len(self.lists[name])

    def lrange(self, name: str, start: int, end: int) -> list[str]:    # end is inclusive; -1 = last
        return self.lists.get(name, [])[start: None if end == -1 else end + 1]

    def ltrim(self, name: str, start: int, end: int) -> bool:
        self.lists[name] = self.lrange(name, start, end)
        return True


_MEMORY = MemoryRedis()


def get_redis(url: str | None = None):
    """REDIS_URL unset → one shared in-process store; otherwise real Redis returning str values."""
    url = url or os.environ.get("REDIS_URL", "")
    if not url:
        return _MEMORY
    from redis import Redis                         # lazy import: the demo needs no server
    return Redis.from_url(url, decode_responses=True)

_cache: dict[int, tuple[float, Overrides]] = {}


def get_overrides(redis, *, max_age_s: float = 5) -> Overrides:
    """Read shared overrides at most once per max_age_s per process; keep the last value if Redis fails."""
    at, value = _cache.get(id(redis), (float("-inf"), Overrides()))
    if time.monotonic() - at >= max_age_s:
        try:
            value = Overrides.from_hash(redis.hgetall(OVERRIDES_KEY))
        except Exception as exc:                    # an ops-store outage must not become an API outage
            print(f"warning: overrides unavailable ({exc!r}); using last known", file=sys.stderr)
        _cache[id(redis)] = (time.monotonic(), value)
    return value


def set_override(redis, key: str, value: str, *, actor: str, reason: str) -> None:
    """Change one lever and append who/what/when/why to ops:audit. An empty value clears the lever."""
    if not reason.strip():
        raise ValueError("every change needs --reason; it goes into the audit log and the postmortem")
    if value and key in ALLOWED and value not in ALLOWED[key]:
        raise ValueError(f"{key} must be one of {sorted(ALLOWED[key])}, got {value!r}")
    if value and key.startswith("tenant_cap:") and not value.isdigit():
        raise ValueError(f"{key} must be a whole number of tokens per hour, got {value!r}")
    if value:
        redis.hset(OVERRIDES_KEY, key, value)
    else:
        redis.hdel(OVERRIDES_KEY, key)
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "actor": actor, "key": key, "value": value, "reason": reason}
    redis.lpush(AUDIT_KEY, json.dumps(entry))
    redis.ltrim(AUDIT_KEY, 0, 999)                  # keep the last 1,000 here; ship older ones to your logs

@dataclass(frozen=True)
class RequestPlan:
    status: int                       # 200 serve · 202 queued as a job · 429 capped · 503 route paused
    mode: str                         # "full" | "retrieval_only" | "queued" | "refused"
    force_fallback: bool = False
    index_version: str | None = None
    approval_only: bool = False
    message: str = ""


def plan_request(route: str, tenant: str, ov: Overrides, *, tokens_this_hour: int = 0) -> RequestPlan:
    """The first call in every API handler. Pure, so each kill switch has a unit test."""
    if route in ov.disabled_routes:
        return RequestPlan(503, "refused", message=f"/{route} is paused by the on-call team; retry later")
    cap = ov.tenant_caps.get(tenant)
    if cap is not None and tokens_this_hour >= cap:
        return RequestPlan(429, "refused", message=f"{tenant} reached its temporary cap of {cap:,} tokens/hour")
    if ov.degraded == "queue":
        return RequestPlan(202, "queued", message="accepted; the answer arrives as a background job (Day 78)")
    mode = "retrieval_only" if ov.degraded == "retrieval_only" else "full"
    return RequestPlan(200, mode, ov.force_fallback, ov.index_version, ov.approval_only)

# R5 calls plan_request() in atlas/api/pipeline.py's guard(), before any other check that costs money.

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--reason", default="", help="why; required for every change")
    p = argparse.ArgumentParser(prog="atlas_ops", description="Atlas kill switches (audited)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("degrade", parents=[common]).add_argument("mode", choices=["on", "queue", "off"])
    sub.add_parser("fallback", parents=[common]).add_argument("mode", choices=["force", "auto"])
    sub.add_parser("approvals", parents=[common]).add_argument("mode", choices=["on", "off"])
    r = sub.add_parser("route", parents=[common])
    r.add_argument("action", choices=["disable", "enable"])
    r.add_argument("name")
    t = sub.add_parser("tenant", parents=[common])
    t.add_argument("action", choices=["cap"])
    t.add_argument("tenant")
    t.add_argument("tokens", help="tokens per hour, or 'clear'")
    i = sub.add_parser("index", parents=[common])
    i.add_argument("action", choices=["use"])
    i.add_argument("name", help="v1, v2 … or 'auto' to follow the index DB")
    return p

def main(argv: list[str] | None = None) -> None:
    a = build_parser().parse_args(argv)
    redis, actor = get_redis(), os.environ.get("ATLAS_OPERATOR") or os.environ.get("USER", "unknown")
    ov = get_overrides(redis, max_age_s=0)                   # operators always want the live value
    if a.cmd == "status":
        print(json.dumps({**ov.__dict__, "disabled_routes": sorted(ov.disabled_routes)}))
        return
    if a.cmd == "degrade":
        key, value = "degraded", {"on": "retrieval_only", "queue": "queue", "off": ""}[a.mode]
    elif a.cmd in ("fallback", "approvals"):
        key = "force_fallback" if a.cmd == "fallback" else "approval_only"
        value = "1" if a.mode in ("force", "on") else ""
    elif a.cmd == "route":
        on = set(ov.disabled_routes)
        routes = on | {a.name} if a.action == "disable" else on - {a.name}
        key, value = "disabled_routes", ",".join(sorted(routes))
    elif a.cmd == "tenant":
        key, value = f"tenant_cap:{a.tenant}", "" if a.tokens == "clear" else a.tokens
    else:
        key, value = "index_version", "" if a.name == "auto" else a.name
    set_override(redis, key, value, actor=actor, reason=a.reason)
    print(f"OK {key}={value or '(cleared)'} by {actor}: {a.reason}")



DEMO = ["degrade on --reason 'provider 503s, breaker open (INC-42)'",
        "route disable investigate --reason 'cut load while degraded'",
        "tenant cap acme 50000 --reason 'acme investigate loop burning tokens'",
        "degrade off", "status"]

if __name__ == "__main__":
    if len(sys.argv) > 1:
        main()
    else:                                                    # demo transcript on the in-process store
        os.environ.setdefault("ATLAS_OPERATOR", "oncall-you")
        for cmd in DEMO:
            print(f"$ atlas_ops {cmd}")
            try:
                main(shlex.split(cmd))
            except ValueError as exc:
                print(f"refused: {exc}")
        ov = get_overrides(get_redis())                      # what any replica sees within 5 s
        print("replica:", plan_request("investigate", "acme", ov).message)
        print("replica:", plan_request("ask", "acme", ov, tokens_this_hour=51_000).message)
