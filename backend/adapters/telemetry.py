"""OpenTelemetry tracing + Prometheus metrics for the platform's own components."""

from __future__ import annotations
import os

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    SimpleSpanProcessor,
    ConsoleSpanExporter,
    BatchSpanProcessor,
)
from opentelemetry.sdk.resources import Resource
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    CollectorRegistry,
    generate_latest,
    CONTENT_TYPE_LATEST,
)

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
ACTION_OUTCOMES = Gauge(
    "cha_bagan_actions_current",
    "Durable action outcomes read from the shared database",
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
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces")
            )
        )
    elif os.environ.get("OTEL_TRACES_EXPORTER", "console") != "none":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    return provider


_provider = _build_provider()
trace.set_tracer_provider(_provider)
tracer = trace.get_tracer("cha-bagan-ops-ai")


def configure_logs():
    import logging

    logger = logging.getLogger("cha_bagan.audit")
    logger.setLevel(logging.INFO)
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        from opentelemetry.sdk.logs import LoggerProvider
        from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
        from opentelemetry.logs import SeverityNumber
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter

        provider = LoggerProvider(resource=_provider.resource)
        provider.add_log_record_processor(
            BatchLogRecordProcessor(
                OTLPLogExporter(endpoint=endpoint.rstrip("/") + "/v1/logs")
            )
        )
        sdk_logger = provider.get_logger("cha-bagan.audit")

        class AuditHandler(logging.Handler):
            def emit(self, record):
                try:
                    sdk_logger.emit(
                        timestamp=int(record.created * 1_000_000_000),
                        severity_text=record.levelname,
                        severity_number=SeverityNumber.INFO,
                        body=record.getMessage(),
                        attributes={"log.logger": record.name},
                    )
                except Exception:
                    self.handleError(record)

        logger.addHandler(AuditHandler())
    elif not logger.handlers:
        logger.addHandler(logging.StreamHandler())


configure_logs()


def metrics_output() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
