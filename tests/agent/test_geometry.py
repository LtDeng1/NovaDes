# -*- coding: utf-8 -*-
"""Geometric verification metrics and the inspect_geometry tool (item 8)."""
from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest
from build123d import Box, Cylinder

from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.geometry import describe_objects, shape_metrics
from cq_editor.agent.tools.base import ToolRegistry
from cq_editor.agent.tools.cad import InspectGeometryTool
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.widgets.ai_cad_host import NovadesCadHost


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
    root = _Node(
        "root",
        children=[
            _Node("box", Box(10, 20, 30)),
            _Node("pin", Cylinder(2, 5)),
            _Node("assembly", children=[_Node("washer", Cylinder(3, 1))]),
        ],
    )
    return SimpleNamespace(CQ=root)


def test_shape_metrics_report_real_dimensions_and_validity():
    metrics = shape_metrics(Box(10, 20, 30))
    assert metrics["volume"] == pytest.approx(6000.0)
    assert metrics["area"] == pytest.approx(2200.0)
    assert metrics["valid"] is True
    assert metrics["counts"]["solids"] == 1
    assert metrics["bbox"]["size"] == [10.0, 20.0, 30.0]

    pin = shape_metrics(Cylinder(2, 5))
    assert pin["cylinder_radii"] == [2.0]
    assert pin["bbox"]["size"] == [4.0, 4.0, 5.0]


def test_describe_objects_merges_totals():
    report = describe_objects(
        [
            {"name": "box", "type": "Part", "shape": Box(10, 20, 30)},
            {"name": "pin", "type": "Part", "shape": Cylinder(2, 5)},
        ]
    )
    assert [item["name"] for item in report["objects"]] == ["box", "pin"]
    totals = report["totals"]
    assert totals["object_count"] == 2
    assert totals["solid_count"] == 2
    assert totals["valid"] is True
    assert totals["volume"] == pytest.approx(6062.831853, rel=1e-5)
    assert totals["bbox_size"] == [10.0, 20.0, 30.0]

    empty = describe_objects([])
    assert empty["objects"] == []
    assert empty["totals"]["valid"] is False


def test_describe_objects_polls_cancellation_between_objects():
    cancel = threading.Event()
    cancel.set()
    report = describe_objects(
        [{"name": "box", "type": "Part", "shape": Box(10, 20, 30)}], cancel
    )
    assert report["ok"] is False
    assert report["cancelled"] is True
    assert report["objects"] == []


def test_host_inspects_the_model_tree_and_filters_by_name(tmp_path):
    host = NovadesCadHost(SimpleNamespace(components={"object_tree": _tree()}))
    report = host.inspect_geometry(meta={})
    assert report["ok"] is True
    assert report["totals"]["object_count"] == 3
    assert report["totals"]["solid_count"] == 3

    pin = host.inspect_geometry(names=["PIN"], meta={})
    assert pin["ok"] is True
    assert [item["name"] for item in pin["objects"]] == ["pin"]
    assert pin["objects"][0]["cylinder_radii"] == [2.0]

    missing = host.inspect_geometry(names=["ghost"], meta={})
    assert missing["ok"] is False
    assert missing["error"] == "object_not_found"
    assert "pin" in missing["available"]


def test_host_reports_no_objects_and_document_change():
    host = NovadesCadHost(SimpleNamespace(components={}))
    empty = host.inspect_geometry(meta={})
    assert empty["ok"] is False and empty["error"] == "no_objects"

    changed = host.inspect_geometry(
        meta={"target_document": "C:/work/other.py"}
    )
    assert changed["ok"] is False
    assert changed["error"] == "document_changed"


def test_inspect_geometry_tool_delegates_and_marks_errors():
    class _Cad:
        def __init__(self):
            self.names = None
            self.meta = None

        def inspect_geometry(self, names=None, meta=None):
            self.names = names
            self.meta = meta
            return {"ok": True, "objects": [], "totals": {}}

    cad = _Cad()
    registry = ToolRegistry()
    registry.register(InspectGeometryTool())
    result = registry.execute(
        ToolCall(id="c1", name="inspect_geometry", arguments={"names": ["box"]}),
        ToolContext(cad, "/tmp", meta={"call_id": "c1"}),
    )
    assert result.is_error is False
    assert cad.names == ["box"]
    assert cad.meta["call_id"] == "c1"
    assert build_default_registry().get("inspect_geometry") is not None