# -*- coding: utf-8 -*-
"""Viewport capture tool and host path handling (readagent item 8)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.tools.viewport import CaptureViewportTool
from cq_editor.widgets.ai_cad_host_viewport import ViewportMixin


class _CaptureHost:
    def __init__(self, data):
        self.data = data
        self.calls = []

    def capture_viewport(self, path="", meta=None, **options):
        self.calls.append((path, dict(meta or {}), dict(options)))
        return dict(self.data)


def _run_tool(host, meta=None, path="", **options):
    tool = CaptureViewportTool()
    context = ToolContext(host, "", meta=dict(meta or {}))
    return tool.run({"path": path, **options}, context)


def test_capture_attaches_an_image_only_for_vision_models():
    host = _CaptureHost(
        {"ok": True, "path": "shot.png", "absolute_path": "/ws/shot.png"}
    )
    with_vision = _run_tool(host, {"vision": True})
    payload = json.loads(with_vision.content)
    assert with_vision.is_error is False
    assert payload["ok"] is True
    assert payload["vision"] is True
    assert with_vision.images == ["/ws/shot.png"]

    without = _run_tool(host, {"vision": False})
    payload = json.loads(without.content)
    assert payload["vision"] is False
    assert without.images == []
    assert "未启用图片输入" in payload["message"]


def test_capture_forwards_camera_display_and_fit():
    host = _CaptureHost(
        {"ok": True, "path": "shot.png", "absolute_path": "/ws/shot.png"}
    )
    result = _run_tool(
        host,
        {"vision": True},
        camera="iso",
        display="wireframe",
        fit=True,
    )
    assert result.is_error is False
    assert host.calls[-1][2] == {
        "camera": "iso",
        "display": "wireframe",
        "fit": True,
    }


def test_capture_reports_missing_host_support():
    result = _run_tool(object())
    payload = json.loads(result.content)
    assert result.is_error is True
    assert payload["error"] == "viewport_unavailable"


def test_capture_propagates_host_errors_without_images():
    host = _CaptureHost({"ok": False, "error": "no_viewport"})
    result = _run_tool(host, {"vision": True})
    payload = json.loads(result.content)
    assert result.is_error is True
    assert payload["error"] == "no_viewport"
    assert result.images == []


# ----------------------------------------------------------------------
# ViewportMixin
# ----------------------------------------------------------------------
class _Viewer:
    def __init__(self, write=True, fail=False):
        self.write = write
        self.fail = fail
        self.redraws = 0
        self.dumps = []
        self.actions = []
        self._global_mode = SimpleNamespace(name="AS_SET")

    def redraw(self):
        self.redraws += 1

    def _get_view(self):
        return self

    def iso_view(self):
        self.actions.append("iso_view")

    def front_view(self):
        self.actions.append("front_view")

    def fit(self):
        self.actions.append("fit")

    def _set_mode(self, name):
        self.actions.append(name + "_view")
        self._global_mode = SimpleNamespace(name=name.upper())

    def shaded_view(self):
        self._set_mode("shaded")

    def wireframe_view(self):
        self._set_mode("wireframe")

    def transparent_view(self):
        self._set_mode("transparent")

    def Dump(self, path):
        self.dumps.append(path)
        if self.fail:
            raise RuntimeError("occt dump failed")
        if self.write:
            Path(path).write_bytes(b"\x89PNG\r\n\x1a\n")


class _ViewportHost(ViewportMixin):
    def __init__(self, viewer, root):
        self.viewer = viewer
        self.root = str(root)

    def _component(self, name):
        return self.viewer if name == "viewer" else None

    def workspace_root(self):
        return self.root

    def model_version(self):
        return {"model_revision": "r1", "model_current": True}


def test_mixin_writes_a_confined_png_and_returns_version(tmp_path):
    viewer = _Viewer()
    host = _ViewportHost(viewer, tmp_path)
    meta = {"workspace_id": str(tmp_path)}

    data = host.capture_viewport("shots/front", meta)

    assert data["ok"] is True
    assert data["format"] == "png"
    assert data["path"] == "shots/front.png"
    assert data["bytes"] > 0
    assert data["model_version"]["model_revision"] == "r1"
    assert viewer.redraws == 1
    assert Path(data["absolute_path"]).is_file()
    assert viewer.dumps == [data["absolute_path"]]


def test_mixin_defaults_to_viewport_png(tmp_path):
    host = _ViewportHost(_Viewer(), tmp_path)
    data = host.capture_viewport("", {"workspace_id": str(tmp_path)})
    assert data["ok"] is True
    assert data["path"] == "viewport.png"
    assert (tmp_path / "viewport.png").is_file()


def test_mixin_applies_camera_display_and_fit(tmp_path):
    viewer = _Viewer()
    host = _ViewportHost(viewer, tmp_path)
    data = host.capture_viewport(
        "shot.png",
        {"workspace_id": str(tmp_path)},
        camera="iso",
        display="wireframe",
        fit=True,
    )
    assert data["ok"] is True
    assert data["camera"] == "iso"
    assert data["display"] == "wireframe"
    assert data["fit"] is True
    assert viewer.actions == ["iso_view", "fit", "wireframe_view"]
    assert viewer.redraws == 1


def test_mixin_rejects_unknown_camera_or_display(tmp_path):
    viewer = _Viewer()
    host = _ViewportHost(viewer, tmp_path)
    meta = {"workspace_id": str(tmp_path)}

    camera = host.capture_viewport("shot.png", meta, camera="perspective")
    assert camera["ok"] is False and camera["error"] == "invalid_camera"
    display = host.capture_viewport("shot.png", meta, display="xray")
    assert display["ok"] is False and display["error"] == "invalid_display"
    assert viewer.dumps == []


def test_mixin_rejects_escape_and_non_png_paths(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    viewer = _Viewer()
    host = _ViewportHost(viewer, root)
    meta = {"workspace_id": str(root)}

    escaped = host.capture_viewport("../escape.png", meta)
    assert escaped["ok"] is False
    assert escaped["error"] == "path_outside_workspace"

    wrong_format = host.capture_viewport("shot.jpg", meta)
    assert wrong_format["ok"] is False
    assert wrong_format["error"] == "unsupported_image_format"
    assert viewer.dumps == []


def test_mixin_reports_capture_failures(tmp_path):
    meta = {"workspace_id": str(tmp_path)}

    missing = _ViewportHost(None, tmp_path).capture_viewport("", meta)
    assert missing["error"] == "no_viewport"

    failing = _ViewportHost(_Viewer(fail=True), tmp_path).capture_viewport("", meta)
    assert failing["ok"] is False
    assert failing["error"] == "capture_failed"
    assert "occt dump failed" in failing["message"]

    empty = _ViewportHost(_Viewer(write=False), tmp_path).capture_viewport("", meta)
    assert empty["error"] == "capture_failed"
    assert "没有生成截图文件" in empty["message"]


def test_document_guard_runs_before_the_viewport(tmp_path):
    class _Guarded(_ViewportHost):
        def _document_guard(self, meta):
            return {"ok": False, "error": "document_changed"}

    viewer = _Viewer()
    host = _Guarded(viewer, tmp_path)
    data = host.capture_viewport("shot.png", {"workspace_id": str(tmp_path)})
    assert data == {"ok": False, "error": "document_changed"}
    assert viewer.dumps == []