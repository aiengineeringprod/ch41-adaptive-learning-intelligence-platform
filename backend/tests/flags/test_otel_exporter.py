"""FEATURE_OTEL_EXPORTER: spans are created and exported. No collector is contacted."""

import pytest
from app.core import telemetry
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

pytestmark = pytest.mark.flags


@pytest.fixture()
def fresh_exporter_state(monkeypatch):
    monkeypatch.setattr(telemetry, "_exporter_configured", False)


def test_spans_reach_an_in_memory_exporter(fresh_exporter_state):
    memory = InMemorySpanExporter()
    assert telemetry.configure_tracing(None, processor=SimpleSpanProcessor(memory)) is True
    with telemetry.tracer.start_as_current_span("workflow.run"), \
            telemetry.tracer.start_as_current_span("agent.knowledge_tracing"):
        pass
    names = [s.name for s in memory.get_finished_spans()]
    assert "workflow.run" in names and "agent.knowledge_tracing" in names


def test_configuration_is_idempotent(fresh_exporter_state):
    assert telemetry.configure_tracing(None, processor=SimpleSpanProcessor(InMemorySpanExporter())) is True
    assert telemetry.configure_tracing(None, processor=SimpleSpanProcessor(InMemorySpanExporter())) is False


def test_no_endpoint_and_no_processor_attaches_nothing(fresh_exporter_state):
    assert telemetry.configure_tracing(None) is False


def test_otlp_endpoint_gets_the_traces_path(fresh_exporter_state, monkeypatch):
    seen: dict = {}

    class FakeOTLP(InMemorySpanExporter):
        def __init__(self, endpoint, timeout):
            super().__init__()
            seen["endpoint"] = endpoint
            seen["timeout"] = timeout

    import opentelemetry.exporter.otlp.proto.http.trace_exporter as otlp

    monkeypatch.setattr(otlp, "OTLPSpanExporter", FakeOTLP)
    assert telemetry.configure_tracing("http://otel-collector:4318/") is True
    assert seen == {"endpoint": "http://otel-collector:4318/v1/traces", "timeout": 5}
