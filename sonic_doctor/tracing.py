"""Send OpenTelemetry spans to a local viewer. Off unless OTEL_EXPORTER_OTLP_ENDPOINT is set.

The Anthropic and MCP SDKs already make a span per model call and per tool call.
They need a registered provider; without one their spans cost nothing and go nowhere.
"""
import os

from opentelemetry import trace

tracer = trace.get_tracer("sonic_doctor")


def start() -> None:
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    provider = TracerProvider()   # flushes by itself when the process exits
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

def trace_id() -> str | None:
    """The current trace's ID as the viewer shows it, or None when tracing is off."""
    context = trace.get_current_span().get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else None
