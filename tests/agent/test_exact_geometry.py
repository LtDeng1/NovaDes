# -*- coding: utf-8 -*-
"""Exact geometry queries and the deep ``check_geometry`` tool (P1)."""
from __future__ import annotations

import json
import threading

import pytest
from build123d import Box, Location

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.exact_geometry import (
    closest_points,
    free_edges,
    is_sound,
    mass_properties,
    overlap_volume,
    self_intersections,
    signed_volume,
    topology_errors,
)
from cq_editor.agent.exact_report import check_objects
from cq_editor.agent.geometry_check_process import run_geometry_check_process
from cq_editor.agent.tools.exact import CheckGeometryTool
from cq_editor.agent.tools.registry import build_default_registry


def test_exact_queries_measure_distance_overlap_and_mass():
    left = Box(10, 10, 10)
    right = Box(10, 10, 10).moved(Location((20, 0, 0)))
    overlap = Box(10, 10, 10).moved(Location((5, 0, 0)))

    assert closest_points(left, right).distance == pytest.approx(10.0)
    assert overlap_volume(left, overlap) == pytest.approx(500.0, rel=1e-6)
    assert overlap_volume(left, right) == pytest.approx(0.0)
    assert signed_volume(left) == pytest.approx(1000.0, rel=1e-6)

    props = mass_properties([(left, 2.0)])
    assert props.volume == pytest.approx(1000.0, rel=1e-6)
    assert props.mass == pytest.approx(2000.0, rel=1e-6)
    assert props.as_dict()["center_of_mass"] == [0.0, 0.0, 0.0]


def test_exact_checks_accept_a_valid_box():
    box = Box(10, 10, 10)
    assert is_sound(box) is True
    assert topology_errors(box) == ()
    assert self_intersections(box) == ()
    assert free_edges(box) == ()


def test_check_objects_reports_overlap_and_clean_findings():
    report = check_objects(
        [
            {"name": "a", "type": "Part", "shape": Box(10, 10, 10)},
            {
                "name": "b",
                "type": "Part",
                "shape": Box(10, 10, 10).moved(Location((5, 0, 0))),
            },
        ],
        checks=["sound", "topology", "boundary_edges", "overlap"],
    )
    assert report["ok"] is True
    assert report["summary"]["unsound"] == []
    assert report["summary"]["topology_error_count"] == 0
    assert report["summary"]["free_edge_count"] == 0
    assert report["summary"]["overlap_count"] == 1
    assert report["overlaps"][0]["volume"] == pytest.approx(500.0, rel=1e-5)
    assert report["has_findings"] is True


def test_check_objects_is_cancellable():
    cancel = threading.Event()
    cancel.set()
    report = check_objects(
        [{"name": "a", "type": "Part", "shape": Box(1, 1, 1)}],
        checks=["sound"],
        cancel=cancel,
    )
    assert report["ok"] is False and report["cancelled"] is True


class _Cad:
    def __init__(self):
        self.names = None
        self.meta = None

    def geometry_input(self, names=None, meta=None):
        self.names = names
        self.meta = meta
        return {
            "ok": True,
            "items": [
                {"name": "box", "type": "Part", "shape": Box(10, 10, 10)}
            ],
            "model_version": {"model_revision": "r1", "model_current": True},
        }


def test_check_geometry_runs_checks_in_a_killable_process():
    report = run_geometry_check_process(
        [{"name": "box", "type": "Part", "shape": Box(10, 10, 10)}],
        ["sound", "topology", "self_intersections", "boundary_edges"],
        timeout=60,
    )
    assert report["ok"] is True
    assert report["summary"]["object_count"] == 1
    assert report["summary"]["unsound"] == []
    assert report["summary"]["topology_error_count"] == 0
    assert report["summary"]["self_intersection_count"] == 0


def test_check_geometry_tool_uses_the_sync_host_path():
    cad = _Cad()
    tool = CheckGeometryTool()
    result = tool.run(
        {"names": ["box"], "checks": ["sound", "topology"]},
        ToolContext(cad, "", meta={"call_id": "c1"}),
    )
    payload = json.loads(result.content)
    assert result.is_error is False
    assert payload["ok"] is True
    assert payload["summary"]["object_count"] == 1
    assert payload["summary"]["unsound"] == []
    assert payload["model_version"]["model_revision"] == "r1"
    assert cad.names == ["box"]


def test_check_geometry_is_registered_as_a_service_tool():
    spec = build_default_registry().get("check_geometry")
    assert spec is not None
    assert spec.spec.execution.value == "service"