# -*- coding: utf-8 -*-
"""The CAD service splits a UI snapshot from service-thread compute (item 6)."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from build123d import Box, Compound, Cylinder, Pos, export_step

from cq_editor.widgets import ai_cad_host as host_module
import cq_editor.widgets.ai_agent_execution as service_module
from cq_editor.widgets.ai_agent_execution import CadToolService


class _Node:
    def __init__(self, name, shape=None, children=()):
        self._name = name
        self.shape = shape
        self.properties = {"Name": name}
        self._children = list(children)

    def childCount(self):
        return len(self._children)

    def child(self, index):
        return self._children[index]

    def text(self, _column):
        return self._name

    def parent(self):
        return None


def _tree():
    return SimpleNamespace(
        CQ=_Node("root", children=[_Node("box", Box(10, 20, 30))])
    )


class SnapshotHost:
    def __init__(self):
        self.calls = []

    def geometry_input(self, names, meta):
        self.calls.append(("geometry_input", tuple(names or ())))
        return {
            "ok": True,
            "items": [
                {"name": "box", "type": "Part", "shape": Box(10, 20, 30)}
            ],
        }

    def export_input(self, fmt, path, meta):
        self.calls.append(("export_input", fmt))
        return {
            "ok": True,
            "fmt": fmt,
            "shapes": [object()],
            "target": "t",
            "root": "r",
        }

    def finish_export(self, prepared, cancel=None):
        self.calls.append(("finish_export", prepared["fmt"], cancel))
        return {
            "ok": True,
            "format": prepared["fmt"],
            "object_count": len(prepared["shapes"]),
        }


def test_geometry_is_snapshotted_on_ui_and_computed_afterward():
    host = SnapshotHost()
    bridged = []
    service = CadToolService(lambda fn: bridged.append(fn) or fn())

    report = service.inspect_geometry(host, ["box"], {}, None)

    assert report["ok"] is True
    assert report["totals"]["volume"] == pytest.approx(6000.0)
    assert host.calls == [("geometry_input", ("box",))]
    assert len(bridged) == 1


def test_export_is_snapshotted_on_ui_and_written_afterward():
    host = SnapshotHost()
    bridged = []
    service = CadToolService(lambda fn: bridged.append(fn) or fn())
    cancel = object()

    exported = service.export_model(host, "stl", "out.stl", {}, cancel)

    assert exported == {"ok": True, "format": "stl", "object_count": 1}
    assert host.calls == [
        ("export_input", "stl"),
        ("finish_export", "stl", cancel),
    ]
    assert len(bridged) == 1


def test_host_export_input_and_finish_are_separate_steps(tmp_path, monkeypatch):
    written = {}

    def fake_export(shapes, fmt, path, precision=0.1):
        written.update(
            shapes=list(shapes), fmt=fmt, precision=precision
        )
        Path(path).write_text("solid", encoding="utf-8")

    monkeypatch.setattr(host_module, "export", fake_export)
    host = host_module.NovadesCadHost(
        SimpleNamespace(components={"object_tree": _tree()})
    )
    meta = {"workspace_id": str(tmp_path)}

    prepared = host.export_input("stl", "out.stl", meta)
    assert prepared["ok"] is True
    assert len(prepared["shapes"]) == 1
    assert not (tmp_path / "out.stl").exists()

    done = host.finish_export(prepared)
    assert done["ok"] is True
    assert done["path"] == "out.stl"
    assert done["object_count"] == 1
    assert written["fmt"] == "stl"
    assert written["precision"] == 0.1
    assert (tmp_path / "out.stl").is_file()

    cancel = threading.Event()
    cancel.set()
    skipped = host.finish_export(prepared, cancel)
    assert skipped["cancelled"] is True


def test_step_export_reads_deliverable_back_for_the_snapshot_revision(tmp_path):
    from cq_editor.agent.documents import report_document

    plate = Box(70, 40, 6)
    hole_positions = {(x, y) for x in (-22, 22) for y in (-12, 12)}
    for x, y in hole_positions:
        plate -= Pos(x, y, 0) * Cylinder(3, 8)
    tree = SimpleNamespace(CQ=_Node("root", children=[_Node("plate", plate)]))
    host = host_module.NovadesCadHost(SimpleNamespace(components={"object_tree": tree}))
    host.last_success_revision = "plate-70"
    target = tmp_path / "out" / "plate.step"
    service = CadToolService(lambda fn: fn())
    done = service.export_model(host, "step", "out/plate.step", {"workspace_id": str(tmp_path)})

    assert done["ok"] and done["published"]
    assert done["model_version"]["model_revision"] == "plate-70"
    assert done["bytes"] == target.stat().st_size
    readback = done["readback"]
    assert readback["ok"] and readback["imported_valid"] and readback["placement_ok"]
    assert readback["imported_bbox_size"] == pytest.approx([70, 40, 6])
    assert readback["imported_volume"] == pytest.approx(readback["live_volume"])
    assert readback["imported_solid_count"] == 1
    holes = report_document(target)["geometry"]["objects"][0]["holes"]
    assert len(holes) == 4
    centers = [hole["center"][:2] for hole in holes]
    assert all(
        any(center == pytest.approx(position, abs=0.01) for center in centers)
        for position in hole_positions
    )
    assert not list(target.parent.glob(".novades-step-*"))


@pytest.mark.parametrize(
    "fault", ["corrupt", "wrong_size", "wrong_volume", "extra_solid", "translated", "cancel"]
)
def test_step_export_keeps_existing_delivery_on_failure(tmp_path, monkeypatch, fault):
    host = host_module.NovadesCadHost(
        SimpleNamespace(components={"object_tree": _tree()})
    )
    target = tmp_path / "out.step"
    export_step(Box(10, 20, 30), target)
    existing = target.read_bytes()
    prepared = host.export_input("step", "out.step", {"workspace_id": str(tmp_path)})
    cancel = threading.Event()

    def faulty_export(shape, fmt, path, precision):
        if fault == "cancel":
            export_step(shape, path)
            cancel.set()
        elif fault == "corrupt":
            Path(path).write_text("not a STEP file", encoding="utf-8")
        elif fault == "wrong_size":
            export_step(Box(12, 20, 30), path)
        elif fault == "wrong_volume":
            export_step(Box(10, 20, 30) - Cylinder(1, 32), path)
        elif fault == "extra_solid":
            halves = [Pos(0, 0, z) * Box(10, 20, 15) for z in (-7.5, 7.5)]
            export_step(Compound(children=halves), path)
        else:
            export_step(Pos(5, 0, 0) * Box(10, 20, 30), path)

    monkeypatch.setattr(host_module, "export", faulty_export)
    done = host.finish_export(prepared, cancel)

    assert done["ok"] is False
    assert target.read_bytes() == existing
    assert not list(target.parent.glob(".novades-step-*"))
    if fault == "cancel":
        assert done["cancelled"] is True
    else:
        assert done["error"] == "step_readback_failed"
        assert done["published"] is False
        assert done["readback"]["ok"] is False
        if fault == "corrupt":
            assert done["readback"]["stage"] == "reimport"
        elif fault == "wrong_size":
            assert done["readback"]["size_ok"] is False
        elif fault == "wrong_volume":
            assert done["readback"]["size_ok"] is True
            assert done["readback"]["volume_ok"] is False
        elif fault == "extra_solid":
            assert done["readback"]["volume_ok"] is True
            assert done["readback"]["solid_ok"] is False
        else:
            assert done["readback"]["size_ok"] is True
            assert done["readback"]["placement_ok"] is False


def test_host_reads_enabled_solver_plugin_from_the_real_store(tmp_path):
    from cq_editor.plugins import PluginStore

    market = tmp_path / "market"
    plugin_dir = market / "calculix"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "id": "calculix",
                "name": "CalculiX 求解器",
                "category": "analysis",
                "kind": "fea_solver",
                "api_version": 1,
                "executable": "ccx",
                "env_var": "NOVADES_CCX",
            }
        ),
        encoding="utf-8",
    )
    store = PluginStore(tmp_path / "plugins.json")
    store.add_source(str(market))
    record = next(item for item in store.plugins if item.name == "CalculiX 求解器")

    host = host_module.NovadesCadHost(
        SimpleNamespace(components={}, plugin_store=store)
    )
    assert host.fea_solver_plugins() == []

    store.install(record.plugin_id)
    config = host.fea_solver_plugins()
    assert len(config) == 1
    assert config[0]["executable"] == "ccx"
    assert config[0]["env_var"] == "NOVADES_CCX"

    store.set_enabled(record.plugin_id, False)
    assert host.fea_solver_plugins() == []


def test_validation_errors_pass_through_without_compute():
    class NoObjects:
        def geometry_input(self, names, meta):
            return {"ok": False, "error": "no_objects"}

        def export_input(self, fmt, path, meta):
            return {"ok": False, "error": "unsupported"}

    host = NoObjects()
    service = CadToolService(lambda fn: fn())

    assert service.inspect_geometry(host, None, {}, None)["error"] == "no_objects"
    assert service.export_model(host, "stl", None, {}, None)["error"] == "unsupported"


def test_run_fea_passes_enabled_solver_plugins(tmp_path, monkeypatch):
    class FeaHost(SnapshotHost):
        def fea_solver_plugins(self):
            self.calls.append(("fea_solver_plugins",))
            return [
                {
                    "name": "CalculiX",
                    "executable": "ccx",
                    "env_var": "NOVADES_CCX",
                }
            ]

    captured = {}

    def fake_analyze(items, options, root, cancel=None):
        captured["options"] = options
        return {
            "ok": True,
            "available": False,
            "status": "not_available",
        }

    monkeypatch.setattr(service_module, "analyze_cantilever", fake_analyze)
    host = FeaHost()
    service = CadToolService(lambda fn: fn())

    result = service.run_fea(
        host, {"part": "box"}, {"workspace_id": str(tmp_path)}, None
    )

    assert result["status"] == "not_available"
    assert captured["options"]["plugin_solvers"] == [
        {
            "name": "CalculiX",
            "executable": "ccx",
            "env_var": "NOVADES_CCX",
        }
    ]
    assert host.calls == [("geometry_input", ("box",)), ("fea_solver_plugins",)]


def test_host_exposes_enabled_solver_configs(tmp_path):
    class Record:
        def solver_config(self):
            return {
                "name": "CalculiX",
                "executable": "ccx",
                "env_var": "NOVADES_CCX",
            }

    class Store:
        def fea_solvers(self):
            return [Record()]

    host = host_module.NovadesCadHost(
        SimpleNamespace(components={}, plugin_store=Store())
    )
    assert host.fea_solver_plugins() == [
        {
            "name": "CalculiX",
            "executable": "ccx",
            "env_var": "NOVADES_CCX",
        }
    ]

    class Broken:
        def fea_solvers(self):
            raise RuntimeError("bad manifest")

    host.window.plugin_store = Broken()
    assert host.fea_solver_plugins() == []
