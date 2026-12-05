"""OpenTelemetry tracing + Prometheus metrics for the platform's own components."""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.resources import Resource
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST

REGISTRY = CollectorRegistry(auto_describe=True)

# --- Prometheus metrics ---
REQUEST_COUNT = Counter(
    "cha_bagan_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
    registry=REGISTRY,
)
REQUEST_LATENCY = Histogram(
    "cha_bagan_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    registry=REGISTRY,
)
INCIDENT_COUNT = Gauge(
    "cha_bagan_incidents_total",
    "Total incidents by status",
    ["status"],
    registry=REGISTRY,
)
ACTION_COUNT = Counter(
    "cha_bagan_actions_total",
    "Total actions by outcome",
    ["outcome"],
    registry=REGISTRY,
)
BURN_RATE = Gauge(
    "cha_bagan_slo_burn_rate",
    "Current SLO burn rate per scenario",
    ["scenario"],
    registry=REGISTRY,
)
BUDGET_REMAINING = Gauge(
    "cha_bagan_error_budget_remaining_fraction",
    "Error budget remaining fraction per scenario",
    ["scenario"],
    registry=REGISTRY,
)


# --- OpenTelemetry tracer ---
def _build_provider() -> TracerProvider:
    resource = Resource.create({"service.name": "cha-bagan-ops-ai"})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    return provider


_provider = _build_provider()
trace.set_tracer_provider(_provider)
tracer = trace.get_tracer("cha-bagan-ops-ai")


def metrics_output() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
