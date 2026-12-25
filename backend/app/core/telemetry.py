"""Structured JSON logs (with redaction), OpenTelemetry spans, Prometheus metrics."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram

SERVICE_NAME = "adaptive-learning-api"
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")

# keys whose values must never reach logs, audit details or error bodies
SENSITIVE_KEYS = re.compile(
    r"(answer_key|password|secret|token|authorization|email|phone|date_of_birth|dob|"
    r"diagnosis|medical|health|diagnos|iban|card|account_number|salary|credential)",
    re.IGNORECASE,
)
REDACTED = "[REDACTED]"

_provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
trace.set_tracer_provider(_provider)
tracer = trace.get_tracer("adaptive-learning")
_exporter_configured = False

WORKFLOW_RUNS = Counter("workflow_runs_total", "Workflow runs by terminal status", ["status"])
WORKFLOW_DURATION = Histogram("workflow_duration_seconds", "Workflow run duration")
AGENT_TRANSITIONS = Counter("agent_transitions_total", "Agent node transitions", ["agent", "outcome"])
APPROVALS = Counter("approvals_total", "Approval state changes", ["state"])
POLICY_DENIALS = Counter("policy_denials_total", "Policy denials", ["action"])
TOOL_FAILURES = Counter("tool_failures_total", "Tool or MCP failures", ["tool"])
UNKNOWN_OUTCOMES = Counter("unknown_outcomes_total", "Side effects with unknown outcome", ["action"])
ATTEMPTS = Counter("attempts_total", "Attempts recorded", ["correct"])


def redact(value: Any, key: str | None = None) -> Any:
    """Recursively redact sensitive keys and sensitive-looking strings."""
    if key and SENSITIVE_KEYS.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {k: redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str) and re.search(r"\b(Bearer\s+\S+|eyJ[A-Za-z0-9_-]{10,})", value):
        return REDACTED
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": correlation_id_var.get(""),
        }
        for field in ("trace_id", "workflow_id", "agent_name", "tool_name", "outcome"):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(redact(payload), default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)


def configure_tracing(endpoint: str | None, *, processor: SpanProcessor | None = None) -> bool:
    """Attach exporters to the process tracer provider. Idempotent.

    FEATURE_OTEL_EXPORTER=true calls this with OTEL_EXPORTER_OTLP_ENDPOINT (OTLP over HTTP, /v1/traces).
    Tests pass an in-memory `processor` instead, so no collector is contacted.
    Returns True when a processor was attached.
    """
    global _exporter_configured
    if _exporter_configured:
        return False
    if processor is not None:
        _provider.add_span_processor(processor)
    elif endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        exporter = OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces", timeout=5)
        _provider.add_span_processor(BatchSpanProcessor(exporter))
    else:
        return False
    _exporter_configured = True
    return True


def current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else ""
