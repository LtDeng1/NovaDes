# -*- coding: utf-8 -*-
"""Tolerance checks must see kernel precision, not display-rounded values.

A 10.0004 mm block checked against 10.0000 ± 0.0001 mm used to pass because the
geometry report rounded the bounding box to three decimals before acceptance.
"""
from __future__ import annotations

import json

import pytest
from build123d import Box, Cylinder

from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.geometry import describe_objects
from cq_editor.agent.tools.acceptance import CheckAcceptanceTool
from cq_editor.agent.tools.base import ToolRegistry

VERSION = {
    "script_revision": "r1",
    "model_revision": "r1",
    "model_current": True,
    "version_verified": True,
}


class _Host:
    def __init__(self, shape, name="block"):
        self.items = [{"name": name, "shape": shape}]
        self.report = describe_objects(self.items)
        self.report["ok"] = True
        self.report["model_version"] = dict(VERSION)
        self.recorded = []

    def inspect_geometry(self, names=None, meta=None):
        return dict(self.report)

    def geometry_input(self, names=None, meta=None):
        return {
            "ok": True,
            "items": list(self.items),
            "model_version": dict(VERSION),
        }

    def record_acceptance(self, payload):
        self.recorded.append(payload)


def _check(host, criterion):
    registry = ToolRegistry()
    registry.register(CheckAcceptanceTool())
    context = ToolContext(host, "", meta={})
    call = ToolCall(
        id="c1", name="check_acceptance", arguments={"criteria": [criterion]}
    )
    return registry.execute(call, context)


def _size(length, tolerance):
    return {
        "kind": "size", "axis": "x", "value": 10.0, "tolerance": tolerance,
    }


def test_geometry_report_keeps_raw_kernel_dimensions():
    host = _Host(Box(10.0004, 20, 30))
    measured = host.report["totals"]["bbox_size"][0]
    assert measured == pytest.approx(10.0004, abs=1e-9)
    assert measured != 10.0  # the old three-decimal report collapsed this


def test_size_just_inside_the_tolerance_passes():
    length = 10.00009  # 0.00009 mm high, tolerance is 0.0001 mm
    host = _Host(Box(length, 20, 30))
    result = _check(host, _size(length, 0.0001))
    payload = json.loads(result.content)
    criterion = payload["acceptance"]["criteria"][0]
    assert result.is_error is False, payload
    assert criterion["status"] == "passed"
    assert criterion["actual"] == pytest.approx(length, abs=1e-9)


@pytest.mark.parametrize("length", [10.00011, 10.0004])
def test_size_just_outside_the_tolerance_fails(length):
    host = _Host(Box(length, 20, 30))
    result = _check(host, _size(length, 0.0001))
    payload = json.loads(result.content)
    criterion = payload["acceptance"]["criteria"][0]
    assert result.is_error is True
    assert criterion["status"] == "failed"
    assert criterion["actual"] == pytest.approx(length, abs=1e-9)
    assert "10.0001" in criterion["detail"] or "10.0004" in criterion["detail"]


def _plate_with_hole(diameter):
    return Box(30, 20, 6) - Cylinder(diameter / 2.0, 10)


def _hole_criterion(tolerance):
    return {
        "kind": "hole_diameter", "value": 6.0, "tolerance": tolerance,
        "count": 1, "count_mode": "exact", "through": True,
    }


def test_hole_diameter_keeps_sub_micron_kernel_precision():
    inside = _Host(_plate_with_hole(6.00019), name="plate")
    passed = json.loads(_check(inside, _hole_criterion(0.0002)).content)
    assert passed["acceptance"]["criteria"][0]["status"] == "passed"

    outside = _Host(_plate_with_hole(6.00021), name="plate")
    rejected = json.loads(_check(outside, _hole_criterion(0.0002)).content)
    criterion = rejected["acceptance"]["criteria"][0]
    assert criterion["status"] == "failed"
    assert criterion["actual"]["diameters"] == [
        pytest.approx(6.00021, abs=1e-9)
    ]