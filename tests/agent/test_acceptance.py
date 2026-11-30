# -*- coding: utf-8 -*-
"""Tolerance-based acceptance criteria (readagent item 8)."""
from __future__ import annotations

import json

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.tools.acceptance import CheckAcceptanceTool
from cq_editor.agent.tools.base import ToolRegistry

REPORT = {
    "objects": [
        {
            "name": "plate",
            "bbox": {"min": [-50, -25, 0], "max": [50, 25, 10],
                     "size": [100.0, 50.0, 10.0]},
            "holes": [{"diameters": [5.0]}, {"diameters": [10.0]}],
        },
        {
            "name": "pin",
            "bbox": {"min": [40, -3, 0], "max": [46, 3, 10],
                     "size": [6.0, 6.0, 10.0]},
            "cylinder_radii": [3.0],
        },
    ],
    "totals": {
        "object_count": 2,
        "solid_count": 2,
        "volume": 1_200.0,
        "area": 640.0,
        "valid": True,
        "bbox_size": [100.0, 50.0, 10.0],
    },
    "truncated": False,
    "model_version": {"model_revision": "r1", "model_current": True},
}


def test_criteria_defaults_and_aliases_are_normalised():
    criteria, errors = parse_criteria(
        [
            {"kind": "overall_size", "axis": "z", "value": 10},
            {"kind": "hole", "target": 5, "tol": 0.2},
            {"kind": "solids", "value": 2},
            {"kind": "valid"},
        ]
    )
    assert errors == []
    assert [item["kind"] for item in criteria] == [
        "size",
        "hole_diameter",
        "solid_count",
        "valid",
    ]
    assert criteria[0]["axis"] == 2
    assert criteria[0]["tolerance"] == 0.01
    assert criteria[1]["tolerance"] == 0.2
    assert criteria[1]["count"] == 1
    assert criteria[2]["tolerance"] == 0
    assert criteria[3]["value"] is True


def test_malformed_criteria_are_reported():
    criteria, errors = parse_criteria(
        [
            "bad",
            {"kind": "unknown", "value": 1},
            {"kind": "size", "value": 10},
            {"kind": "hole_diameter"},
            {"kind": "volume", "value": 1, "tolerance": -1},
            {"kind": "hole_diameter", "value": 5, "count": 0},
        ]
    )
    assert criteria == []
    assert len(errors) == 6
    assert "criteria[0]" in errors[0]
    assert "kind" in errors[1]
    assert "axis" in errors[2]
    assert "value" in errors[3]
    assert "tolerance" in errors[4]
    assert "count" in errors[5]


def test_evaluation_reports_each_criterion():
    criteria, _ = parse_criteria(
        [
            {"kind": "size", "axis": "x", "value": 100, "tolerance": 0.5},
            {"kind": "hole_diameter", "value": 5, "tolerance": 0.05},
            {"kind": "solid_count", "value": 2},
            {"kind": "volume", "value": 1_200, "tolerance": 1},
            {"kind": "valid", "value": True},
        ]
    )
    accepted = evaluate_acceptance(REPORT, criteria)
    assert accepted["ok"] is True
    assert accepted["passed"] == 5 and accepted["failed"] == 0
    assert all(item["passed"] for item in accepted["criteria"])

    failing, _ = parse_criteria(
        [
            {"kind": "size", "axis": "y", "value": 60, "tolerance": 0.5},
            {"kind": "hole_diameter", "value": 5, "count": 2},
            {"kind": "solid_count", "value": 3},
        ]
    )
    rejected = evaluate_acceptance(REPORT, failing)
    assert rejected["ok"] is False
    assert rejected["failed"] == 3
    assert len(rejected["failures"]) == 3
    by_kind = {item["kind"]: item for item in rejected["criteria"]}
    assert by_kind["size"]["actual"] == 50.0
    assert by_kind["hole_diameter"]["actual"]["matched"] == 1
    assert by_kind["solid_count"]["actual"] == 2


def test_hole_count_ignores_external_cylinder_radii():
    criteria, _ = parse_criteria(
        [{"kind": "hole_diameter", "value": 6, "tolerance": 0.01}]
    )
    accepted = evaluate_acceptance(REPORT, criteria)
    detail = accepted["criteria"][0]["actual"]
    assert detail["matched"] == 0
    assert sorted(detail["diameters"]) == [5.0, 10.0]


def test_acceptance_counts_two_equal_holes_in_one_solid():
    from build123d import Box, Cylinder, Pos
    from cq_editor.agent.geometry import describe_objects

    plate = Box(30, 20, 6) - Pos(-8, 0, 0) * Cylinder(3, 10)
    plate -= Pos(8, 0, 0) * Cylinder(3, 10)
    report = describe_objects([{"name": "plate", "shape": plate}])
    criteria, errors = parse_criteria([
        {"kind": "hole_diameter", "value": 6, "count": 2, "count_mode": "exact",
         "through": True, "spacing": 16, "spacing_tolerance": 0.01},
        {"kind": "hole_diameter", "value": 6, "center": [8, 0, 0], "depth": 6},
    ])
    assert not errors
    assert evaluate_acceptance(report, criteria)["ok"]


class _Host:
    def __init__(self, report):
        self.report = report
        self.calls = 0

    def inspect_geometry(self, names=None, meta=None):
        self.calls += 1
        data = dict(self.report)
        data["ok"] = True
        return data


def _execute(host, criteria, service=None):
    registry = ToolRegistry()
    registry.register(CheckAcceptanceTool())
    context = ToolContext(host, "", service=service)
    call = ToolCall(
        id="c1", name="check_acceptance", arguments={"criteria": criteria}
    )
    return registry.execute(call, context)


def test_tool_returns_pass_fail_and_version():
    result = _execute(
        _Host(REPORT),
        [{"kind": "size", "axis": "x", "value": 100, "tolerance": 0.5}],
    )
    payload = json.loads(result.content)
    assert result.is_error is False
    assert payload["ok"] is True
    assert payload["acceptance"]["passed"] == 1
    assert payload["totals"]["bbox_size"] == [100.0, 50.0, 10.0]
    assert payload["model_version"]["model_revision"] == "r1"


def test_tool_marks_failed_acceptance_as_error():
    result = _execute(
        _Host(REPORT),
        [{"kind": "solid_count", "value": 9}],
    )
    payload = json.loads(result.content)
    assert result.is_error is True
    assert payload["ok"] is False
    assert "solid_count" in payload["acceptance"]["failures"][0]


def test_invalid_criteria_do_not_inspect():
    host = _Host(REPORT)
    result = _execute(host, [{"kind": "size", "value": 10}])
    payload = json.loads(result.content)
    assert result.is_error is True
    assert payload["error"] == "invalid_criteria"
    assert host.calls == 0


def test_empty_criteria_are_rejected():
    criteria, errors = parse_criteria([])
    assert criteria == []
    assert "至少需要一个检查项" in errors[0]

    criteria, errors = parse_criteria(None)
    assert criteria == []
    assert "必须是数组" in errors[0]

    host = _Host(REPORT)
    result = _execute(host, [])
    assert result.is_error is True
    assert "至少需要 1 项" in result.content
    assert host.calls == 0


def test_service_lane_is_preferred_for_measurement():
    host = _Host(REPORT)
    seen = {}

    class Service:
        def inspect_geometry(self, cad, names, meta, cancel):
            seen["names"] = names
            data = dict(REPORT)
            data["ok"] = True
            return data

    result = _execute(
        host, [{"kind": "valid", "value": True}], service=Service()
    )
    payload = json.loads(result.content)
    assert payload["ok"] is True
    assert seen == {"names": None}
    assert host.calls == 0

def test_stale_model_cannot_pass_current_model_acceptance():
    report = {**REPORT, "model_version": {"model_revision": "old", "model_current": False}}
    result = _execute(_Host(report), [{"kind": "size", "axis": "x", "value": 100}])
    payload = json.loads(result.content)
    assert result.is_error
    assert payload["error"] == "model_stale"
    assert payload["acceptance"]["ok"]


def test_use_saved_parameter_tolerance_instead_of_model_supplied_value():
    ctx = ToolContext(_Host(REPORT), "", meta={
        "design_constraints": {
            "dimensions": [{"scope": "plate", "label": "length", "value": "10.01",
                            "unit": "cm", "tolerance": "0.02"}],
        },
    })
    result = CheckAcceptanceTool().run({"criteria": [
        {"kind": "size", "axis": "x", "parameter": "length", "scope": "plate",
         "value": 500, "tolerance": 0},
    ]}, ctx)
    assert not result.is_error
    item = json.loads(result.content)["acceptance"]["criteria"][0]
    assert item["target"] == 100.1
    assert item["tolerance"] == 0.2


def test_coaxial_blind_holes_across_a_solid_web_count_separately():
    from build123d import Box, Cylinder, Pos
    from cq_editor.agent.geometry import describe_objects

    plate = Box(30, 20, 10) - Pos(0, 0, -5) * Cylinder(3, 6)
    plate -= Pos(0, 0, 5) * Cylinder(3, 6)
    report = describe_objects([{"name": "plate", "shape": plate}])
    criteria, errors = parse_criteria([{
        "kind": "hole_diameter", "value": 6, "count": 2, "count_mode": "exact",
        "through": False, "depth": 3,
    }])
    assert not errors
    assert evaluate_acceptance(report, criteria)["ok"]
