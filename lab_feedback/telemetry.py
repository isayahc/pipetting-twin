"""OpenTelemetry setup for AG2 agent runs.

The app records spans locally so each browser-triggered run can show the
agent turn, LLM calls, and tool calls without needing an external collector.
If OTEL_EXPORTER_OTLP_ENDPOINT is set, spans are also exported via OTLP/gRPC.
"""

from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from autogen.beta.middleware.builtin import TelemetryMiddleware
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter, SpanExportResult


RECORD_DIR = Path(__file__).resolve().parents[1] / "run-records"
TRACE_FILE = RECORD_DIR / "traces.jsonl"

_LOCK = threading.RLock()
_PROVIDER: TracerProvider | None = None


class LocalJsonSpanExporter(SpanExporter):
    """Append compact span records to JSONL for the run-history UI."""

    def export(self, spans: tuple[ReadableSpan, ...] | list[ReadableSpan]) -> SpanExportResult:
        RECORD_DIR.mkdir(parents=True, exist_ok=True)
        with _LOCK, TRACE_FILE.open("a", encoding="utf-8") as fh:
            for span in spans:
                record = _span_to_record(span)
                fh.write(json.dumps(record, sort_keys=True) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None


def _span_to_record(span: ReadableSpan) -> dict[str, Any]:
    context = span.get_span_context()
    parent_id = None
    if span.parent:
        parent_id = f"{span.parent.span_id:016x}"

    attrs = dict(span.attributes or {})
    return {
        "trace_id": f"{context.trace_id:032x}",
        "span_id": f"{context.span_id:016x}",
        "parent_span_id": parent_id,
        "name": span.name,
        "kind": span.kind.name,
        "status": span.status.status_code.name,
        "start_time": _ns_to_iso(span.start_time),
        "end_time": _ns_to_iso(span.end_time),
        "duration_ms": round((span.end_time - span.start_time) / 1_000_000, 2)
        if span.start_time and span.end_time
        else None,
        "attributes": attrs,
        "events": [
            {
                "name": event.name,
                "timestamp": _ns_to_iso(event.timestamp),
                "attributes": dict(event.attributes or {}),
            }
            for event in span.events
        ],
    }


def _ns_to_iso(value: int | None) -> str | None:
    if not value:
        return None
    return datetime.fromtimestamp(value / 1_000_000_000, UTC).isoformat()


def configure_tracing() -> TracerProvider:
    """Configure and return the singleton tracer provider."""
    global _PROVIDER
    if _PROVIDER is not None:
        return _PROVIDER

    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    provider = TracerProvider(
        resource=Resource.create({"service.name": "lab-automation-feedback"})
    )
    provider.add_span_processor(SimpleSpanProcessor(LocalJsonSpanExporter()))

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))

    try:
        trace.set_tracer_provider(provider)
    except Exception:
        # Another library may already have set the global provider. AG2 still
        # receives this explicit provider through TelemetryMiddleware.
        pass

    _PROVIDER = provider
    return provider


def agent_telemetry(agent_name: str, model: str) -> list[TelemetryMiddleware]:
    """Return privacy-conscious telemetry middleware for one AG2 agent."""
    capture_content = os.getenv("AG2_TELEMETRY_CAPTURE_CONTENT", "").lower() in {
        "1",
        "true",
        "yes",
    }
    return [
        TelemetryMiddleware(
            tracer_provider=configure_tracing(),
            agent_name=agent_name,
            model_name=model,
            capture_content=capture_content,
        )
    ]


@contextmanager
def run_span(run_id: str, run_type: str, model: str) -> Iterator[str]:
    """Create a parent span for one recorded run and yield its trace id."""
    configure_tracing()
    tracer = trace.get_tracer("lab-feedback-runs")
    with tracer.start_as_current_span(f"lab_run {run_type}") as span:
        span.set_attribute("lab.run_id", run_id)
        span.set_attribute("lab.run_type", run_type)
        span.set_attribute("gen_ai.request.model", model)
        trace_id = f"{span.get_span_context().trace_id:032x}"
        yield trace_id

