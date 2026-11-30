# -*- coding: utf-8 -*-
"""Run traces: spans, phases and tool/subprocess classification (item 7)."""
from __future__ import annotations

import pytest

from cq_editor.agent.contracts import ToolCall
from cq_editor.agent.trace import (
    RunTrace,
    SUBPROCESS_TOOLS,
    span,
    trace_tool_call,
)

from minimal_loop import make_loop, text_script, tool_script


def test_span_records_duration_and_attributes():
    trace = RunTrace("run_1")
    with trace.span("provider.request", attempt=1) as active:
        active.attributes["status"] = "ok"
    summary = trace.to_dict()
    assert summary["run_id"] == "run_1"
    assert summary["phase_counts"] == {"provider": 1}
    assert summary["phases"]["provider"] >= 0.0
    assert summary["spans"][0]["attributes"]["attempt"] == 1
    assert summary["spans"][0]["attributes"]["status"] == "ok"


def test_error_span_is_marked_and_re_raised():
    trace = RunTrace()
    with pytest.raises(ValueError):
        with trace.span("tool.probe"):
            raise ValueError("boom")
    summary = trace.to_dict()
    assert summary["spans"][0]["status"] == "error"
    assert "boom" in summary["spans"][0]["error"]
    assert summary["phase_errors"] == {"tool": 1}


def test_none_trace_is_a_no_op():
    with span(None, "provider.request") as active:
        assert active is None


def test_tool_and_subprocess_spans_use_registry_metadata():
    trace = RunTrace()
    registry = type("Registry", (), {"get": lambda self, name: None})()
    trace_tool_call(
        trace, ToolCall(id="c1", name="run_cq_script"), registry,
        lambda: "ran",
    )
    trace_tool_call(
        trace, ToolCall(id="c2", name="write_code"), registry,
        lambda: "wrote",
    )
    summary = trace.to_dict()
    assert "run_cq_script" in SUBPROCESS_TOOLS
    assert summary["phase_counts"] == {"subprocess": 1, "tool": 1}
    names = {item["name"] for item in summary["spans"]}
    assert names == {"subprocess.run_cq_script", "tool.write_code"}


def test_loop_trace_contains_provider_tool_and_phase_totals(tmp_path):
    loop, session, _, _ = make_loop(
        tmp_path, [tool_script(), text_script("done")]
    )
    result = loop.run(session, "go")
    assert result["status"] == "completed"
    trace = loop.trace
    assert trace is not None
    summary = trace.to_dict()
    assert summary["phase_counts"]["provider"] == 2
    assert summary["phase_counts"]["tool"] == 1
    assert summary["spans"][0]["name"] == "provider.request"
    assert summary["span_count"] >= 3


def test_serialized_spans_are_bounded():
    trace = RunTrace(max_spans=5)
    for index in range(12):
        with trace.span("tool.step", index=index):
            pass
    summary = trace.to_dict()
    assert summary["span_count"] == 5
    assert len(summary["spans"]) == 5
    assert summary["spans"][-1]["attributes"]["index"] == 11