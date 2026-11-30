# atlas/tracing.py (Day 42, compact): spans per node; exports to Phoenix/OTLP when one is reachable.
# Install: uv add opentelemetry-sdk arize-phoenix-otel · Env: ATLAS_TRACING=0, ATLAS_OTLP_ENDPOINT
import os
import socket
import sys
from contextlib import contextmanager
from urllib.parse import urlparse

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


def setup_tracing(project: str = "atlas", endpoint: str | None = None):
    if os.environ.get("ATLAS_TRACING", "1") == "0":
        return None
    endpoint = endpoint or os.environ.get("ATLAS_OTLP_ENDPOINT", "http://localhost:6006/v1/traces")
    u = urlparse(endpoint)
    try:
        socket.create_connection((u.hostname or "localhost", u.port or 80), timeout=0.3).close()
    except OSError:
        print(f"tracing: {endpoint} unreachable; spans stay in memory", file=sys.stderr)
        return None
    from phoenix.otel import register  # plain OTLP, so the endpoint needn't be Phoenix
    return register(project_name=project, endpoint=endpoint, protocol="http/protobuf",
                    batch=True, auto_instrument=True, verbose=False)


def attach_memory_exporter() -> InMemorySpanExporter:
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):  # tracing off: install a bare SDK provider
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    return memory


@contextmanager
def step_span(name: str, kind: str, **attrs):
    with trace.get_tracer("atlas").start_as_current_span(name, attributes={"atlas.kind": kind, **attrs}) as span:
        yield span  # an exception inside is recorded on the span
