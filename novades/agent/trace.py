# -*- coding: utf-8 -*-
"""Run tracing: one span per model request, tool/subprocess and storage write.

The event log answers "what happened"; a trace answers "where did the time go".
Spans are grouped by their name prefix (``provider``, ``tool``, ``subprocess``,
``storage``) so the run summary can show per-phase totals without a separate
aggregation pass in the UI.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

# Tool names whose wall time is dominated by a CAD subprocess/export.
SUBPROCESS_TOOLS = frozenset({"run_cq_script", "export_model"})
MAX_SPANS = 300
MAX_SERIALIZED_SPANS = 80
_ERROR_LIMIT = 300


@dataclass
class TraceSpan:
    name: str
    started_at: float
    duration_ms: float = 0.0
    status: str = "ok"
    attributes: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "duration_ms": round(self.duration_ms, 1),
            "status": self.status,
            "attributes": self.attributes,
            "error": self.error,
        }


class RunTrace:
    def __init__(self, run_id: str = "", max_spans: int = MAX_SPANS):
        self.run_id = str(run_id or "")
        self.created_at = time.time()
        self.started_at = time.monotonic()
        self.spans: list[TraceSpan] = []
        self.max_spans = max(1, int(max_spans))

    def _add(self, span: TraceSpan) -> None:
        self.spans.append(span)
        overflow = len(self.spans) - self.max_spans
        if overflow > 0:
            del self.spans[:overflow]

    @contextmanager
    def span(self, span_name: str, **attributes: Any) -> Iterator[TraceSpan]:
        span = TraceSpan(
            name=span_name,
            started_at=time.monotonic(),
            attributes=dict(attributes),
        )
        try:
            yield span
        except Exception as exc:  # noqa: BLE001 - recorded, then re-raised
            span.status = "error"
            span.error = str(exc)[:_ERROR_LIMIT]
            raise
        finally:
            span.duration_ms = max(
                0.0, (time.monotonic() - span.started_at) * 1000.0
            )
            self._add(span)

    def duration_ms(self) -> float:
        return max(0.0, (time.monotonic() - self.started_at) * 1000.0)

    def to_dict(self) -> dict[str, Any]:
        phases: dict[str, float] = {}
        counts: dict[str, int] = {}
        errors: dict[str, int] = {}
        for span in self.spans:
            phase = span.name.split(".", 1)[0] or "other"
            phases[phase] = phases.get(phase, 0.0) + span.duration_ms
            counts[phase] = counts.get(phase, 0) + 1
            if span.status != "ok":
                errors[phase] = errors.get(phase, 0) + 1
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "duration_ms": round(self.duration_ms(), 1),
            "phases": {key: round(value, 1) for key, value in phases.items()},
            "phase_counts": counts,
            "phase_errors": errors,
            "span_count": len(self.spans),
            "spans": [
                span.to_dict()
                for span in self.spans[-MAX_SERIALIZED_SPANS:]
            ],
        }


@contextmanager
def span(
    trace: RunTrace | None, span_name: str, **attributes: Any
) -> Iterator[Any]:
    """No-op span when tracing is disabled (unit tests, direct loops)."""
    if trace is None:
        yield None
        return
    with trace.span(span_name, **attributes) as item:
        yield item


def trace_tool_call(
    trace: RunTrace | None,
    call: Any,
    registry: Any,
    run_it: Callable[[], Any],
) -> Any:
    """Wraps one tool call; script/export tools become ``subprocess`` spans."""
    phase = "subprocess" if call.name in SUBPROCESS_TOOLS else "tool"
    attributes: dict[str, Any] = {
        "name": call.name,
        "call_id": call.id,
    }
    tool = registry.get(call.name) if registry is not None else None
    if tool is not None:
        attributes["execution"] = tool.spec.execution.value
    with span(trace, "{}.{}".format(phase, call.name), **attributes):
        return run_it()


__all__ = [
    "MAX_SERIALIZED_SPANS",
    "MAX_SPANS",
    "SUBPROCESS_TOOLS",
    "RunTrace",
    "TraceSpan",
    "span",
    "trace_tool_call",
]