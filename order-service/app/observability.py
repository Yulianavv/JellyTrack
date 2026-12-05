from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

from fastapi import FastAPI
from opentelemetry import _logs, metrics, trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode

from app.config import (
    DEPLOYMENT_ENVIRONMENT,
    OTEL_EXPORTER_OTLP_ENDPOINT,
    OTEL_METRIC_EXPORT_INTERVAL_MS,
    OTEL_SERVICE_NAME,
    SERVICE_VERSION,
)


STRUCTURED_LOG_FIELDS: tuple[str, ...] = (
    "operation",
    "order_id",
    "product_id",
    "quantity",
    "status",
    "duration_ms",
)


class JsonLogFormatter(logging.Formatter):
    def __init__(self, service_name: str) -> None:
        super().__init__()
        self._service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            ).isoformat(),
            "level": record.levelname,
            "service.name": self._service_name,
            "message": record.getMessage(),
        }

        for field_name in STRUCTURED_LOG_FIELDS:
            value = getattr(record, field_name, None)
            if value is not None:
                payload[field_name] = value

        current_span = trace.get_current_span()
        span_context = current_span.get_span_context() if current_span else None
        if span_context and span_context.is_valid:
            payload["trace_id"] = f"{span_context.trace_id:032x}"
            payload["span_id"] = f"{span_context.span_id:016x}"

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


@dataclass(frozen=True)
class ServiceMetrics:
    requests_total: metrics.Counter
    errors_total: metrics.Counter
    request_duration_ms: metrics.Histogram


@dataclass(frozen=True)
class TelemetryRuntime:
    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    logger_provider: LoggerProvider
    logger: logging.Logger
    tracer: trace.Tracer
    service_metrics: ServiceMetrics

    def shutdown(self) -> None:
        self.logger_provider.shutdown()
        self.meter_provider.shutdown()
        self.tracer_provider.shutdown()


_runtime: TelemetryRuntime | None = None


def setup_telemetry(app: FastAPI) -> TelemetryRuntime:
    global _runtime
    if _runtime is not None:
        return _runtime

    base_endpoint = OTEL_EXPORTER_OTLP_ENDPOINT.rstrip("/")
    resource = Resource.create(
        {
            "service.name": OTEL_SERVICE_NAME,
            "service.version": SERVICE_VERSION,
            "deployment.environment": DEPLOYMENT_ENVIRONMENT,
        }
    )

    # Traces -> OTLP HTTP (/v1/traces)
    tracer_provider = TracerProvider(resource=resource)
    span_exporter = OTLPSpanExporter(endpoint=f"{base_endpoint}/v1/traces")
    tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))
    trace.set_tracer_provider(tracer_provider)

    # Metrics -> OTLP HTTP (/v1/metrics)
    metric_exporter = OTLPMetricExporter(endpoint=f"{base_endpoint}/v1/metrics")
    metric_reader = PeriodicExportingMetricReader(
        exporter=metric_exporter,
        export_interval_millis=OTEL_METRIC_EXPORT_INTERVAL_MS,
    )
    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )
    metrics.set_meter_provider(meter_provider)

    # Logs -> OTLP HTTP (/v1/logs) + JSON stdout console
    logger_provider = LoggerProvider(resource=resource)
    log_exporter = OTLPLogExporter(endpoint=f"{base_endpoint}/v1/logs")
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
    _logs.set_logger_provider(logger_provider)

    service_logger = logging.getLogger(OTEL_SERVICE_NAME)
    service_logger.setLevel(logging.INFO)
    service_logger.propagate = False
    service_logger.handlers.clear()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(JsonLogFormatter(service_name=OTEL_SERVICE_NAME))
    service_logger.addHandler(console_handler)

    otlp_handler = LoggingHandler(
        level=logging.INFO,
        logger_provider=logger_provider,
    )
    service_logger.addHandler(otlp_handler)

    # Instrument FastAPI and HTTPX for distributed context propagation (W3C traceparent)
    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
    )
    HTTPXClientInstrumentor().instrument(tracer_provider=tracer_provider)

    tracer = trace.get_tracer(OTEL_SERVICE_NAME, SERVICE_VERSION)
    meter = metrics.get_meter(OTEL_SERVICE_NAME, SERVICE_VERSION)

    # Low-cardinality metrics only (no order_id, trace_id, customer_name, etc.)
    service_metrics = ServiceMetrics(
        requests_total=meter.create_counter(
            name="jellytrack_requests_total",
            description="Total business operations handled by the service.",
            unit="1",
        ),
        errors_total=meter.create_counter(
            name="jellytrack_errors_total",
            description="Total business or system errors recorded by the service.",
            unit="1",
        ),
        request_duration_ms=meter.create_histogram(
            name="jellytrack_request_duration_ms",
            description="Operation execution latency in milliseconds.",
            unit="ms",
        ),
    )

    _runtime = TelemetryRuntime(
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
        logger_provider=logger_provider,
        logger=service_logger,
        tracer=tracer,
        service_metrics=service_metrics,
    )
    return _runtime


def get_logger() -> logging.Logger:
    return logging.getLogger(OTEL_SERVICE_NAME)


def get_tracer() -> trace.Tracer:
    return trace.get_tracer(OTEL_SERVICE_NAME, SERVICE_VERSION)


def get_service_metrics() -> ServiceMetrics | None:
    return _runtime.service_metrics if _runtime is not None else None


def record_operation_metrics(
    operation: str,
    status_label: str,
    http_status_code: int,
    duration_ms: float,
    error_type: str | None = None,
) -> None:
    service_metrics = get_service_metrics()
    if service_metrics is None:
        return

    base_attributes = {
        "operation": operation,
        "status": status_label,
        "http.status_code": http_status_code,
    }
    service_metrics.requests_total.add(1, attributes=base_attributes)
    service_metrics.request_duration_ms.record(
        duration_ms,
        attributes={"operation": operation, "status": status_label},
    )
    if error_type is not None:
        service_metrics.errors_total.add(
            1,
            attributes={
                "operation": operation,
                "error_type": error_type,
                "http.status_code": http_status_code,
            },
        )


def record_span_exception(span: trace.Span, exc: Exception) -> None:
    span.record_exception(exc)
    span.set_status(Status(StatusCode.ERROR, str(exc)))
