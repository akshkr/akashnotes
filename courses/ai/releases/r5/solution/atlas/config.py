# atlas/config.py: Day 82's rule, config from the environment: every ATLAS_* setting read and checked once,
# at boot, naming every problem. Stdlib only. Env: ATLAS_* (see .env.example)
# ATLAS_BACKEND=reference also needs R2-R4's modules and the constants they import from this file
# (MODEL, DATA_DIR, STATE_DIR, ...): add that block above Settings when you bring them in.
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


class ConfigError(RuntimeError):
    """Startup configuration is invalid; the message lists every problem found."""


def _split(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


@dataclass(frozen=True)
class Settings:
    env: Literal["dev", "staging", "prod"]
    release: str
    model: str
    fallback_models: tuple[str, ...]
    embed_model: str
    data_dir: Path
    redis_url: str
    database_url: str | None
    api_url: str
    allowed_origins: tuple[str, ...]
    backend: Literal["reference", "stub"] = "stub"   # R5: which R2-R4 sit behind the API
    index_version: str = "v1"                       # R5: in every cache key, so Day 88's re-index can't serve stale hits
    phoenix_endpoint: str | None = None             # R5: OTLP URL, e.g. http://localhost:6006/v1/traces; None = off
    cache_threshold: float = 0.95                   # R5: from Day 85's threshold sweep
    state_dir: Path = Path(".atlas")                # keys.db, events.db
    release_file: Path = Path("release.toml")       # Day 87's pins and canaries

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        """Every knob from the environment, checked once; ConfigError lists every problem found."""
        e = os.environ if environ is None else environ
        env, backend = e.get("ATLAS_ENV", "dev"), e.get("ATLAS_BACKEND", "stub")
        problems: list[str] = []
        if env not in ("dev", "staging", "prod"):
            problems.append(f"ATLAS_ENV must be dev, staging or prod, not {env!r}")
        required = ["ATLAS_RELEASE", "ATLAS_REDIS_URL"] + (["OPENAI_API_KEY"] if backend == "reference" else [])
        if env != "dev" and (missing := [k for k in required if not e.get(k)]):
            problems.append("missing " + ", ".join(missing))
        if backend not in ("reference", "stub") or (env == "prod" and backend == "stub"):
            problems.append(f"ATLAS_BACKEND={backend!r} is not allowed in {env}")
        origins = _split(e.get("ATLAS_ALLOWED_ORIGINS", "http://localhost:7860"))
        if env != "dev" and "*" in origins:          # the UI's browser origin only, outside dev
            problems.append("ATLAS_ALLOWED_ORIGINS='*' is only allowed in dev")
        try:
            threshold = float(e.get("ATLAS_CACHE_THRESHOLD", "0.95"))
        except ValueError:
            threshold = -1.0
        if not 0 < threshold <= 1:
            problems.append("ATLAS_CACHE_THRESHOLD must be a number in (0, 1]")
        if problems:
            raise ConfigError(f"ATLAS_ENV={env}: " + "; ".join(problems))
        return cls(env=env, release=e.get("ATLAS_RELEASE", "dev"),  # type: ignore[arg-type]
                   model=e.get("ATLAS_MODEL", "gpt-6-luna"),
                   fallback_models=_split(e.get("ATLAS_FALLBACK_MODELS", "gpt-6.1-terra")),
                   embed_model=e.get("ATLAS_EMBED_MODEL", "text-embedding-3-small"),
                   data_dir=Path(e.get("ORBIT_DATA", "datasets/orbit")),
                   redis_url=e.get("ATLAS_REDIS_URL", "redis://localhost:6379/0"),
                   database_url=e.get("ATLAS_DATABASE_URL") or None,
                   api_url=e.get("ATLAS_API_URL", "http://localhost:8000"), allowed_origins=origins,
                   backend=backend, index_version=e.get("ATLAS_INDEX_VERSION", "v1"),  # type: ignore[arg-type]
                   phoenix_endpoint=e.get("ATLAS_PHOENIX_ENDPOINT") or None, cache_threshold=threshold,
                   state_dir=Path(e.get("ATLAS_STATE_DIR", ".atlas")),
                   release_file=Path(e.get("ATLAS_RELEASE_FILE", "release.toml")))

if __name__ == "__main__":
    s = Settings.from_env({"ATLAS_REDIS_URL": "fake://"})
    print(s.env, s.backend, s.model, s.fallback_models, s.index_version)
    try:
        Settings.from_env({"ATLAS_ENV": "prod", "ATLAS_RELEASE": "3f2c1ab", "ATLAS_REDIS_URL": "redis://r:6379/0"})
    except ConfigError as err:
        print(f"ConfigError: {err}")
