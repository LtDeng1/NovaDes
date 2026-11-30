# -*- coding: utf-8 -*-
from __future__ import annotations

import json

from cq_editor.agent.artifacts import ArtifactStore
from cq_editor.agent.contracts import ToolCall, ToolContext, ToolResult, ToolRisk, ToolSpec
from cq_editor.agent.revisions import code_revision
from cq_editor.agent.tools.base import (
    MAX_TOOL_CONTENT,
    FunctionTool,
    ToolArgumentError,
    ToolRegistry,
    registry_with,
    validate_arguments,
)
from cq_editor.agent.tools.registry import build_default_registry


class FakeHost:
    def __init__(self, root):
        self.root = str(root)
        self.runs = []
        self.error = None
        self.objects = [{"name": "part", "type": "Part", "depth": 0}]

    def get_state(self):
        return {"workspace_root": self.root, "objects": self.objects}

    def get_code(self):
        return {"filename": "m.py", "code": "Box(1,1,1)"}

    def write_code(self, code, summary="", expected_revision=None, meta=None):
        self.last_code = code
        return {
            "ok": True,
            "changed": True,
            "filename": "m.py",
            "revision": code_revision(code),
        }

    def edit_code(
        self,
        old_string,
        new_string,
        replace_all=False,
        expected_revision=None,
        meta=None,
    ):
        return {"ok": True, "replacements": 1, "revision": "r"}

    def run_code(self, code=None, expected_revision=None, cancel=None, meta=None):
        self.runs.append(code)
        self.error = {"summary": "ValueError: no", "line": 4} if "BAD" in (code or "") else None
        if self.error:
            return {"ok": False, **self.error}
        return {"ok": True, "objects": self.objects, "duration_ms": 2}

    def get_runtime_error(self):
        return self.error

    def get_objects(self):
        return self.objects

    def export_model(self, fmt, path=None):
        return {"ok": True, "format": fmt, "path": path or "export." + fmt}

    def workspace_root(self):
        return self.root

    def focus_line(self, line):
        return None

    def list_checkpoints(self, meta=None, limit=20):
        return {"ok": True, "checkpoints": []}

    def restore_checkpoint(self, checkpoint_id, meta=None, rerun=False, cancel=None):
        return {"ok": False, "error": "checkpoint_not_found"}


def ctx(tmp_path):
    return ToolContext(FakeHost(tmp_path), str(tmp_path))


def registry():
    return build_default_registry()


def call(name, **arguments):
    return ToolCall(id="c1", name=name, arguments=arguments)


def test_default_registry_names():
    names = registry().names()
    for expected in ("get_workspace_state", "write_and_run", "export_model", "read_file"):
        assert expected in names
    assert len(names) == len(set(names))


def test_unknown_tool_returns_error(tmp_path):
    result = registry().execute(call("nope"), ctx(tmp_path))
    assert result.is_error
    assert "未知工具" in result.content


def test_argument_type_validation(tmp_path):
    result = registry().execute(call("write_code", code=123), ctx(tmp_path))
    assert result.is_error
    assert "code" in result.content and "字符串" in result.content


def test_required_argument_validation():
    spec = ToolSpec(
        name="x",
        description="d",
        parameters={
            "type": "object",
            "properties": {"a": {"type": "string"}},
            "required": ["a"],
            "additionalProperties": False,
        },
    )
    try:
        validate_arguments(spec, {})
    except ToolArgumentError as exc:
        assert "a" in str(exc)
    else:
        raise AssertionError("missing required argument was accepted")
    try:
        validate_arguments(spec, {"a": "ok", "b": 1})
    except ToolArgumentError as exc:
        assert "未知参数" in str(exc)
    else:
        raise AssertionError("unknown argument was accepted")


def test_export_format_enum(tmp_path):
    result = registry().execute(call("export_model", format="obj"), ctx(tmp_path))
    assert result.is_error
    assert "必须是" in result.content


def test_write_and_run_reports_runtime_error(tmp_path):
    context = ctx(tmp_path)
    result = registry().execute(
        call("write_and_run", code="from build123d import *\nBAD = 1\n"), context
    )
    payload = json.loads(result.content)
    assert result.is_error
    assert payload["ok"] is False
    assert payload["line"] == 4
    assert context.cad.runs == ["from build123d import *\nBAD = 1\n"]


def test_get_runtime_error_wraps_none(tmp_path):
    result = registry().execute(call("get_runtime_error"), ctx(tmp_path))
    payload = json.loads(result.content)
    assert payload == {"has_error": False, "error": None}


def test_fs_tools_stay_inside_workspace(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    context = ToolContext(FakeHost(root), str(root))

    read = registry().execute(call("read_file", path="../secret.txt"), context)
    assert read.is_error
    assert "不在工作区" in read.content

    write = registry().execute(
        call("write_text_file", path="../evil.txt", content="x"), context
    )
    assert write.is_error
    assert not (tmp_path / "evil.txt").exists()


def test_fs_round_trip(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    context = ToolContext(FakeHost(root), str(root))

    write = registry().execute(
        call("write_text_file", path="parts/plate.py", content="PLATE = 1\n"),
        context,
    )
    assert json.loads(write.content)["ok"] is True

    read = registry().execute(call("read_file", path="parts/plate.py"), context)
    assert json.loads(read.content)["content"] == "PLATE = 1\n"

    listing = registry().execute(call("list_files", pattern="*.py"), context)
    assert json.loads(listing.content)["files"][0]["path"].endswith("plate.py")

    found = registry().execute(call("search_text", query="PLATE"), context)
    assert json.loads(found.content)["matches"][0]["line"] == 1


def test_tool_exception_is_caught(tmp_path):
    def boom(arguments, context):
        raise RuntimeError("kaboom")

    tool = FunctionTool(
        ToolSpec(
            name="boom",
            description="boom",
            parameters={"type": "object", "properties": {}},
            risk=ToolRisk.READ,
        ),
        boom,
    )
    result = registry_with(tool).execute(call("boom"), ctx(tmp_path))
    assert result.is_error
    assert "kaboom" in result.content


def test_large_results_are_archived_and_summarised(tmp_path):
    tool = FunctionTool(
        ToolSpec(
            name="big",
            description="big",
            parameters={"type": "object", "properties": {}},
            risk=ToolRisk.READ,
        ),
        lambda arguments, context: ToolResult(
            call_id="", name="", content="x" * (MAX_TOOL_CONTENT + 10)
        ),
    )
    context = ToolContext(
        FakeHost(tmp_path),
        str(tmp_path),
        artifact_store=ArtifactStore(tmp_path / "artifacts"),
    )
    result = registry_with(tool).execute(call("big"), context)
    payload = json.loads(result.content)
    assert len(result.content) <= MAX_TOOL_CONTENT
    assert payload["truncated"] is True
    assert payload["result_chars"] == MAX_TOOL_CONTENT + 10
    assert payload["artifact"]["chars"] == MAX_TOOL_CONTENT + 10


def test_registry_rejects_duplicate_names():
    tool = FunctionTool(
        ToolSpec(name="same", description="d", parameters={}), lambda a, c: None
    )
    registry_instance = registry_with(tool)
    try:
        registry_instance.register(tool)
    except ValueError as exc:
        assert "Duplicate" in str(exc)
    else:
        raise AssertionError("duplicate tool was accepted")
    assert isinstance(registry_instance, ToolRegistry)
