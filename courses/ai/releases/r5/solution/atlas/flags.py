# atlas/flags.py: Day 87's release config (release.toml), sticky canary buckets and the canary gate.
# Install: uv add "pydantic>=2"    No key, no services. scripts/release_gate.py feeds canary_gate().
from __future__ import annotations

import hashlib
import math
import time
import tomllib
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from atlas.api.auth import Principal


class Canary(BaseModel):
    flag: str                                # "<prompt|model>.<name>", e.g. "prompt.ask"
    control: str
    candidate: str
    pct: int = Field(ge=0, le=100)
    unit: Literal["tenant", "user", "request"] = "user"


class ReleaseConfig(BaseModel):
    prompts: dict[str, str]
    models: dict[str, str]
    canaries: list[Canary] = Field(default_factory=list)

    @model_validator(mode="after")
    def control_is_the_pin(self) -> ReleaseConfig:
        for c in self.canaries:              # a canary compares against what everyone else runs
            kind, name = c.flag.split(".", 1)
            pinned = {"prompt": self.prompts, "model": self.models}.get(kind, {}).get(name)
            if pinned != c.control:
                raise ValueError(f"{c.flag}: control {c.control!r} is not the pinned {pinned!r}")
        return self


def load_release(path: Path = Path("release.toml")) -> ReleaseConfig:
    with path.open("rb") as f:               # tomllib only reads binary files
        return ReleaseConfig.model_validate(tomllib.load(f))

class ReleaseWatcher:
    """Re-reads release.toml when its bytes change; a bad edit keeps the last good config."""

    def __init__(self, path: Path, min_interval_s: float = 2.0) -> None:
        self.path, self.min_interval_s = path, min_interval_s
        self.cfg = load_release(path)        # fail fast at boot: there is no last-good yet
        self._digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self._checked = time.monotonic()
        self.last_error: str | None = None

    def get(self) -> ReleaseConfig:
        if time.monotonic() - self._checked < self.min_interval_s:
            return self.cfg                  # cheap path for most requests
        self._checked = time.monotonic()
        raw = self.path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != self._digest:
            try:
                self.cfg = ReleaseConfig.model_validate(tomllib.loads(raw.decode()))
                self._digest, self.last_error = digest, None
            except ValueError as e:          # TOMLDecodeError and ValidationError are ValueErrors
                self.last_error = f"{type(e).__name__}: {e}".splitlines()[0]
        return self.cfg


def bucket(unit_id: str, flag: str) -> int:
    """0-99, stable across processes and machines (built-in hash() is not)."""
    return int(hashlib.sha256(f"{flag}:{unit_id}".encode()).hexdigest()[:8], 16) % 100


def variant_for(p: Principal, canary: Canary, *,
                user_id: str | None = None) -> Literal["control", "canary"]:
    unit_id = {"tenant": p.tenant_id, "user": user_id or p.key_id,
               "request": uuid.uuid4().hex}[canary.unit]
    return "canary" if bucket(unit_id, canary.flag) < canary.pct else "control"


def resolve(kind: Literal["prompt", "model"], name: str, p: Principal, cfg: ReleaseConfig,
            *, user_id: str | None = None) -> tuple[str, str]:
    for c in cfg.canaries:
        if c.flag == f"{kind}.{name}":
            v = variant_for(p, c, user_id=user_id)
            return (c.candidate if v == "canary" else c.control), v
    return {"prompt": cfg.prompts, "model": cfg.models}[kind][name], "control"


def resolve_prompt(name: str, p: Principal, cfg: ReleaseConfig, *,
                   user_id: str | None = None) -> tuple[str, str]:
    return resolve("prompt", name, p, cfg, user_id=user_id)

@dataclass
class VariantStats:
    n: int
    pass_rate: float
    citation_rate: float
    p95_ms: float
    cost_per_request: float
    error_rate: float
    n_gold: int | None = None    # gold requests behind citation_rate (Day 87); None = the same as n


LOWER_IS_BETTER = {"p95_ms", "cost_per_request", "error_rate"}


@dataclass
class Guard:
    metric: str
    max_drop: float          # rates: points (0.05 = 5 pts); p95/cost: relative (0.2 = +20%)
    min_samples: int = 50


@dataclass
class GateDecision:
    action: Literal["promote", "hold", "rollback"]
    reasons: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.action.upper()}: " + "; ".join(self.reasons or ["all guards within limits"])


def samples(s: VariantStats, metric: str) -> int:
    """The requests a metric was measured on: the citation rate comes from gold questions only."""
    return s.n_gold if metric == "citation_rate" and s.n_gold is not None else s.n


def canary_gate(stats: dict[str, VariantStats], guards: list[Guard]) -> GateDecision:
    ctl, can = stats["control"], stats["canary"]
    breached, waiting, short = [], [], []
    for g in guards:
        n = min(samples(ctl, g.metric), samples(can, g.metric))   # at 100% there is no control left
        if n < g.min_samples:
            short.append(n)
        a, b = getattr(ctl, g.metric), getattr(can, g.metric)
        if g.metric.endswith("_rate"):       # absolute points
            worse = (b - a) if g.metric in LOWER_IS_BETTER else (a - b)
            label = f"{g.metric} {(b - a) * 100:+.1f} pts"
        else:                                # relative change vs control
            worse = (b - a) / a if a else 0.0
            label = f"{g.metric} {worse * 100:+.0f}%"
        if math.isnan(worse) or n < g.min_samples:
            if not math.isnan(worse) and worse > g.max_drop:
                waiting.append(f"{label} (n={n} < {g.min_samples})")
        elif worse > g.max_drop:
            breached.append(f"{label} (limit {g.max_drop:g}, n={n})")
    if breached:
        return GateDecision("rollback", breached)
    if short:
        return GateDecision("hold", waiting or [f"not enough samples (n={min(short)})"])
    return GateDecision("promote")

GUARDS = [Guard("pass_rate", 0.03), Guard("citation_rate", 0.05), Guard("p95_ms", 0.20),
          Guard("cost_per_request", 0.25), Guard("error_rate", 0.02)]
RELEASE_TOML = """[prompts]
ask = "v3"
[models]
ask = "gpt-6-luna"
[[canaries]]
flag = "prompt.ask"
control = "v3"
candidate = "v4"
pct = 10
unit = "user"
"""

