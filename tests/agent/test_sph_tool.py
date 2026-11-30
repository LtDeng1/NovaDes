# -*- coding: utf-8 -*-
"""run_sph tool registration and graceful degradation without a solver."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import ToolContext, ToolRisk
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.agent.tools.sph import RunSphTool


def _ctx(tmp_path):
    return ToolContext(cad=None, workspace_root=str(tmp_path))


def test_registry_contains_run_sph():
    registry = build_default_registry()
    assert "run_sph" in registry.names()
    spec = registry.get("run_sph").spec
    assert spec.risk == ToolRisk.EXECUTE
    assert spec.cancellation.supported
    assert spec.timeout.seconds >= 3600


def test_missing_binary_reports_not_available(tmp_path, monkeypatch):
    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    result = RunSphTool().run({"case": "dam"}, _ctx(tmp_path))
    data = json.loads(result.content)
    assert not result.is_error
    assert data["ok"] and data["available"] is False
    assert data["status"] == "not_available"
    assert "NOVADES_SPH" in data["install_hint"]
    assert (tmp_path / "tmp").is_dir()  # the deck was still generated


def test_invalid_study_is_a_tool_error(tmp_path, monkeypatch):
    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    result = RunSphTool().run(
        {"case": "dam", "study": {"nx": 1}}, _ctx(tmp_path)
    )
    data = json.loads(result.content)
    assert result.is_error
    assert data["error"] == "invalid_case"
    assert "不小于 2" in data["message"]


def test_unsupported_backend_is_refused(tmp_path):
    result = RunSphTool().run({"backend": "cuda"}, _ctx(tmp_path))
    data = json.loads(result.content)
    assert data["error"] == "backend_not_supported"


def test_known_backends_pass_the_backend_gate(tmp_path, monkeypatch):
    # cpu-gpu/mpi are accepted names; without a binary they degrade to
    # not_available rather than backend_not_supported.
    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    for backend in ("cpu", "cpu-gpu", "mpi"):
        result = RunSphTool().run({"backend": backend}, _ctx(tmp_path))
        data = json.loads(result.content)
        assert data.get("error") != "backend_not_supported"
        assert data["available"] is False


def test_case_dir_outside_workspace_is_refused(tmp_path):
    result = RunSphTool().run(
        {"case_dir": str(tmp_path.parent / "elsewhere")}, _ctx(tmp_path)
    )
    data = json.loads(result.content)
    assert data["error"] == "invalid_case"
    assert "工作区内" in data["message"]


class _FakeCad:
    def __init__(self, payload):
        self._payload = payload

    def geometry_input(self, names, meta):
        return self._payload


def test_geometry_mode_passes_model_items_and_version(tmp_path, monkeypatch):
    from build123d import Box

    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    cad = _FakeCad({
        "ok": True,
        "items": [{"name": "water", "shape": Box(100, 100, 100)}],
        "model_version": "v1",
    })
    ctx = ToolContext(cad=cad, workspace_root=str(tmp_path))
    result = RunSphTool().run(
        {"case": "geometry", "study": {"spacing_m": 0.01, "part": "water"}}, ctx
    )
    data = json.loads(result.content)
    assert data["ok"] and data["available"] is False  # no solver, but prepared
    assert data["case_kind"] == "geometry"
    assert data["particle_count"] == 1000
    assert data["wall_count"] == 6
    assert data["model_version"] == "v1"


def test_geometry_mode_propagates_geometry_input_failure(tmp_path):
    cad = _FakeCad({"ok": False, "error": "no_objects", "message": "请先运行脚本"})
    ctx = ToolContext(cad=cad, workspace_root=str(tmp_path))
    result = RunSphTool().run({"case": "geometry"}, ctx)
    data = json.loads(result.content)
    assert result.is_error
    assert data["error"] == "no_objects"


def test_stl_source_bypasses_model_snapshot(tmp_path, monkeypatch):
    import build123d as bd

    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    bd.export_stl(bd.Box(100, 100, 100), str(tmp_path / "box.stl"))
    # The model snapshot would fail, but an STL source needs no model.
    cad = _FakeCad({"ok": False, "error": "no_objects", "message": "请先运行脚本"})
    ctx = ToolContext(cad=cad, workspace_root=str(tmp_path))
    result = RunSphTool().run(
        {"case": "geometry", "study": {"spacing_m": 0.02, "stl": "box.stl"}}, ctx
    )
    data = json.loads(result.content)
    assert data["ok"] and data["available"] is False  # prepared, no solver
    assert data["stl_source"] is True
    assert data["particle_count"] == 125
    assert data.get("error") != "no_objects"


def test_study_uses_stl_detection(tmp_path):
    from cq_editor.agent.tools.sph_common import study_uses_stl

    root = str(tmp_path)
    assert study_uses_stl({"study": {"stl": "a.stl"}}, root) is True
    assert study_uses_stl({"study": {"spacing_m": 0.01}}, root) is False
    assert study_uses_stl({"study": None}, root) is False
    assert study_uses_stl({"study": '{"stl": "a.stl"}'}, root) is True
    assert study_uses_stl({}, root) is False