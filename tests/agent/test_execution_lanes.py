# -*- coding: utf-8 -*-
"""Capability-based execution lanes and the UI call bridge (item 6)."""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import pytest

from cq_editor.agent.artifacts import ArtifactStore
from cq_editor.agent.contracts import (
    ToolCall,
    ToolContext,
    ToolExecutionMode,
    ToolResult,
    ToolSpec,
)
from cq_editor.agent.tools.base import FunctionTool, registry_with
from cq_editor.agent.tools.fs_write import WriteTextFileTool
from cq_editor.agent.tools.registry import build_default_registry
from execution_lane_support import (
    LaneController,
    call,
    tool,
    worker_thread,
)

UI_TOOLS = {
    "capture_viewport",
    "edit_code",
    "get_editor_code",
    "get_model_objects",
    "get_runtime_error",
    "get_workspace_state",
    "restore_checkpoint",
    "run_current_script",
    "show_sph_frame",
    "update_plan",
    "write_and_run",
    "write_code",
}
WORKER_TOOLS = {
    "edit_text_file",
    "list_checkpoints",
    "list_files",
    "load_skill",
    "read_artifact",
    "read_file",
    "scaffold_project",
    "search_text",
    "sph_job_cancel",
    "sph_job_status",
    "write_text_file",
}
SERVICE_TOOLS = {
    "check_acceptance",
    "check_dfm",
    "check_geometry",
    "export_drawing",
    "export_model",
    "inspect_document",
    "inspect_geometry",
    "list_references",
    "run_fea",
    "run_sph",
    "start_sph_job",
}


def test_builtin_tools_declare_their_execution_lane():
    specs = {spec.name: spec for spec in build_default_registry().specs()}
    for name in UI_TOOLS:
        assert specs[name].execution == ToolExecutionMode.UI, name
    for name in WORKER_TOOLS:
        assert specs[name].execution == ToolExecutionMode.WORKER, name
    for name in SERVICE_TOOLS:
        assert specs[name].execution == ToolExecutionMode.SERVICE, name
    assert UI_TOOLS | WORKER_TOOLS | SERVICE_TOOLS == set(specs)


def test_worker_tool_runs_on_the_calling_thread_without_the_ui_queue(monkeypatch):
    worker_thread(monkeypatch)
    seen = {}

    def run(arguments, ctx):
        seen["thread"] = threading.get_ident()
        seen["has_service"] = ctx.service is not None
        seen["has_ui_call"] = callable(ctx.ui_call)
        return ToolResult(call_id="", name="", content=json.dumps({"ok": True}))

    controller = LaneController(tool("probe", ToolExecutionMode.WORKER, run))
    result = controller.dispatch(call("probe"))

    assert json.loads(result.content) == {"ok": True}
    assert seen["thread"] == threading.get_ident()
    assert seen["has_service"] is True
    assert seen["has_ui_call"] is True
    assert controller._toolRequested.box is None


def test_dispatch_projects_vision_support_into_the_tool_context(monkeypatch):
    worker_thread(monkeypatch)
    seen = {}

    def run(arguments, ctx):
        seen.update(ctx.meta)
        return ToolResult(call_id="", name="", content=json.dumps({"ok": True}))

    controller = LaneController(tool("probe", ToolExecutionMode.WORKER, run))
    controller._config = SimpleNamespace(
        provider=SimpleNamespace(supports_vision=True)
    )
    result = controller.dispatch(call("probe"))

    assert result.is_error is False
    assert seen["vision"] is True
    assert seen["run_id"] == ""
    assert seen["workspace_id"] == "D:/ws"


def test_ui_tool_still_marshals_to_the_qt_thread(monkeypatch):
    worker_thread(monkeypatch)
    seen = []

    def run(arguments, ctx):
        seen.append(threading.get_ident())
        return ToolResult(call_id="", name="", content=json.dumps({"ok": True}))

    controller = LaneController(tool("probe", ToolExecutionMode.UI, run))
    controller._toolRequested.handler = controller._run_tool_on_ui
    result = controller.dispatch(call("probe"))

    assert result.is_error is False
    assert controller._toolRequested.box is not None
    assert seen == [threading.get_ident()]


def test_service_tool_runs_off_thread_and_keeps_the_ui_bridge(monkeypatch):
    worker_thread(monkeypatch)
    main_ident = threading.get_ident()
    seen = {}
    bridged = []

    def run(arguments, ctx):
        seen["worker"] = threading.get_ident()
        seen["value"] = ctx.ui_call(lambda: "ui")
        seen["has_service"] = ctx.service is not None
        return ToolResult(call_id="", name="", content=json.dumps({"ok": True}))

    controller = LaneController(tool("heavy", ToolExecutionMode.SERVICE, run))
    original = controller._callRequested.handler

    def bridge(box):
        bridged.append(box)
        original(box)

    controller._callRequested.handler = bridge
    try:
        result = controller.dispatch(call("heavy"))
    finally:
        controller._shutdown_tool_dispatch()

    assert json.loads(result.content) == {"ok": True}
    assert seen["worker"] != main_ident
    assert seen["value"] == "ui"
    assert seen["has_service"] is True
    assert len(bridged) == 1


def test_service_call_is_cancelled_while_it_waits(monkeypatch):
    worker_thread(monkeypatch)
    started = threading.Event()
    release = threading.Event()

    def run(arguments, ctx):
        started.set()
        release.wait(5)
        return ToolResult(call_id="", name="", content="late")

    controller = LaneController(tool("slow", ToolExecutionMode.SERVICE, run))
    timer = threading.Timer(0.2, controller.cancel)
    timer.start()
    try:
        begin = time.monotonic()
        result = controller.dispatch(call("slow"))
        elapsed = time.monotonic() - begin
    finally:
        release.set()
        timer.cancel()
        controller._shutdown_tool_dispatch()

    assert started.wait(1)
    assert result.cancelled is True
    assert elapsed < 2.0


def test_ui_call_uses_the_bridge_and_times_out_safely(monkeypatch):
    worker_thread(monkeypatch)
    controller = LaneController()
    boxes = []

    def bridge(box):
        boxes.append(box)
        controller._run_ui_call(box)

    controller._callRequested.handler = bridge
    assert controller._ui_call(lambda: "ui-value") == "ui-value"
    assert len(boxes) == 1

    controller._callRequested.handler = None
    with pytest.raises(TimeoutError):
        controller._ui_call(lambda: None, timeout=0.05)
    late = controller._callRequested.box
    executed = []
    late["call"] = lambda: executed.append(1)
    controller._run_ui_call(late)
    assert executed == []


def test_worker_file_write_takes_the_checkpoint_through_ui_call(tmp_path):
    class CheckpointHost:
        def __init__(self):
            self.records = []

        def record_file_change(
            self, path, previous, existed, next_revision,
            tool="", meta=None, workspace_root="",
        ):
            self.records.append((path, existed, workspace_root))
            return {"ok": True, "checkpoint": {"id": "cp1"}}

    host = CheckpointHost()
    bridged = []

    def ui_call(fn):
        bridged.append(threading.get_ident())
        return fn()

    ctx = ToolContext(host, str(tmp_path), ui_call=ui_call)
    result = WriteTextFileTool().run(
        {"path": "parts/a.py", "content": "A = 1\n"}, ctx
    )
    data = json.loads(result.content)
    assert data["ok"] is True
    assert data["checkpoint"] == {"id": "cp1"}
    assert len(bridged) == 1
    assert (tmp_path / "parts" / "a.py").read_text(encoding="utf-8") == "A = 1\n"


def test_oversized_result_save_uses_the_worker_hook(tmp_path):
    seen = []

    def run_worker(fn):
        seen.append(threading.get_ident())
        return fn()

    tool_instance = FunctionTool(
        ToolSpec(
            name="big",
            description="d",
            parameters={},
            max_output_chars=1_000,
        ),
        lambda arguments, ctx: ToolResult(
            call_id="", name="", content="x" * 5_000
        ),
    )
    context = ToolContext(
        object(),
        str(tmp_path),
        artifact_store=ArtifactStore(tmp_path / "artifacts"),
        run_worker=run_worker,
    )
    result = registry_with(tool_instance).execute(
        ToolCall(id="c1", name="big"), context
    )
    data = json.loads(result.content)
    assert data["artifact"]["chars"] == 5_000
    assert seen