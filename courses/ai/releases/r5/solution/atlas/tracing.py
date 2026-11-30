# atlas/tracing.py (Day 12 + Day 42): one trace per request, nested step spans, numbers from spans.
# Install: uv add opentelemetry-sdk arize-phoenix-otel openinference-instrumentation-openai
# Env: ATLAS_TRACING=0 (no exporter), ATLAS_OTLP_ENDPOINT, ATLAS_OTLP_HEADERS ("k=v,k2=v2")
# Services: `phoenix serve` (optional; without it spans stay in memory only)
from __future__ import annotations

import os
import socket
from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from statistics import quantiles
from urllib.parse import urlparse

from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

PHOENIX_URL = "http://localhost:6006/v1/traces"
OI_KINDS = {"chain", "retriever", "llm", "tool", "agent", "embedding", "reranker", "guardrail"}


def _reachable(url: str, timeout: float = 0.3) -> bool:
    u = urlparse(url)
    port = u.port or (443 if u.scheme == "https" else 80)
    try:
        with socket.create_connection((u.hostname or "localhost", port), timeout=timeout):
            return True
    except OSError:
        return False


def setup_tracing(project: str = "atlas", *, endpoint: str | None = None,
                  capture_content: bool = False) -> TracerProvider | None:
    """Send spans to Phoenix or any OTLP/HTTP backend. Returns None when no exporter is attached."""
    endpoint = endpoint or os.environ.get("ATLAS_OTLP_ENDPOINT", PHOENIX_URL)
    if os.environ.get("ATLAS_TRACING", "1") == "0" or not _reachable(endpoint):
        print(f"tracing: no exporter ({endpoint} is off or unreachable); in-memory spans still work")
        return None
    if not capture_content:  # read by OpenInference when it patches the SDK
        os.environ.setdefault("OPENINFERENCE_HIDE_INPUTS", "true")
        os.environ.setdefault("OPENINFERENCE_HIDE_OUTPUTS", "true")
    from phoenix.otel import register  # speaks plain OTLP, so the endpoint needn't be Phoenix

    raw = os.environ.get("ATLAS_OTLP_HEADERS", "")  # auth for hosted backends
    headers = dict(h.split("=", 1) for h in raw.split(",") if "=" in h) or None
    provider = register(project_name=project, endpoint=endpoint, headers=headers,
                        protocol="http/protobuf", batch=True, auto_instrument=True, verbose=False)
    print(f"tracing → {endpoint} (project {project!r})")
    return provider

def attach_memory_exporter() -> InMemorySpanExporter:
    """Copy every finished span into memory, beside whatever backend is configured."""
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):  # tracing off: install a bare SDK provider
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))  # in-process, so no network cost
    return memory


@contextmanager
def step_span(name: str, kind: str, **attrs) -> Iterator[trace.Span]:
    """One timed step. `kind` picks Phoenix's view; attrs become searchable span attributes."""
    oi_kind = kind.upper() if kind in OI_KINDS else "UNKNOWN"
    with trace.get_tracer("atlas").start_as_current_span(
            name, attributes={"atlas.kind": kind, "openinference.span.kind": oi_kind, **attrs}) as span:
        yield span  # an exception raised in here is recorded on the span, which is marked ERROR


@dataclass
class StepStats:
    name: str
    n: int
    p50_ms: float
    p95_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    error_rate: float


def _pct(values: list[float], p: int) -> float:
    return values[0] if len(values) == 1 else quantiles(values, n=100, method="inclusive")[p - 1]


def summarize_spans(spans: Iterable[ReadableSpan]) -> list[StepStats]:
    """Group Atlas spans by name: p50/p95 latency, tokens, $ and error rate. Slowest p95 first."""
    groups: dict[str, list[ReadableSpan]] = defaultdict(list)
    for s in spans:
        if "atlas.kind" in (s.attributes or {}):
            groups[s.name].append(s)
    rows = []
    for name, group in groups.items():
        ms = [(s.end_time - s.start_time) / 1e6 for s in group]  # OTel timestamps are nanoseconds
        attrs = [s.attributes for s in group]
        rows.append(StepStats(
            name, len(group), _pct(ms, 50), _pct(ms, 95),
            sum(int(a.get("gen_ai.usage.input_tokens", 0)) for a in attrs),
            sum(int(a.get("gen_ai.usage.output_tokens", 0)) for a in attrs),
            sum(float(a.get("atlas.cost_usd", 0.0)) for a in attrs),
            sum(s.status.status_code is StatusCode.ERROR for s in group) / len(group)))
    return sorted(rows, key=lambda r: r.p95_ms, reverse=True)


def print_table(rows: list[StepStats]) -> None:
    print(f"{'step':<16}{'n':>4}{'p50 ms':>9}{'p95 ms':>9}{'in tok':>9}{'out tok':>9}{'$':>10}{'err':>6}")
    for r in rows:
        print(f"{r.name:<16}{r.n:>4}{r.p50_ms:>9.0f}{r.p95_ms:>9.0f}{r.input_tokens:>9,}"
              f"{r.output_tokens:>9,}{r.cost_usd:>10.5f}{r.error_rate:>6.0%}")


if __name__ == "__main__":  # offline smoke test: three fake requests, no backend needed
    import time

    setup_tracing()
    memory = attach_memory_exporter()
    for delay_ms in (40, 60, 400):
        with step_span("ask", "chain"), step_span("search", "retriever"):
            time.sleep(delay_ms / 1000)
    print_table(summarize_spans(memory.get_finished_spans()))
