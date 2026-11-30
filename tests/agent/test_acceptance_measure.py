# -*- coding: utf-8 -*-
"""Wall and assembly measurements flow into acceptance criteria.

The cheap geometry report has no wall or pair-distance data.  The acceptance
tool must request those measurements when the criteria need them, and must
leave the criterion ``not_checked`` when a named object is missing.
"""
from __future__ import annotations

import json

from build123d import Box, Pos

from cq_editor.agent.acceptance_measure import measure_for_acceptance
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


def _items():
    return [
        {"name": "plate", "shape": Box(20, 20, 5)},
        {"name": "pin", "shape": Pos(15, 0, 0) * Box(4, 4, 4)},
    ]


class _Host:
    def __init__(self, items):
        self.items = items
        self.report = describe_objects(items)
        self.report["ok"] = True
        self.report["model_version"] = dict(VERSION)
        self.recorded = []

    def geometry_input(self, names=None, meta=None):
        return {
            "ok": True,
            "items": list(self.items),
            "model_version": dict(VERSION),
        }

    def inspect_geometry(self, names=None, meta=None):
        return dict(self.report)

    def record_acceptance(self, payload):
        self.recorded.append(payload)


def _execute(host, criteria):
    registry = ToolRegistry()
    registry.register(CheckAcceptanceTool())
    context = ToolContext(host, "", meta={})
    call = ToolCall(
        id="c1", name="check_acceptance", arguments={"criteria": criteria}
    )
    return registry.execute(call, context)


def test_measure_for_acceptance_reports_wall_and_pair_distance():
    measured = measure_for_acceptance(
        _items(), wall=True, pairs=[["plate", "pin"]]
    )
    assert measured["ok"] is True
    assert measured["totals"]["min_wall"] is not None
    pair = measured["assembly"]["pairs"][0]
    assert pair["a"] == "plate" and pair["b"] == "pin"
    assert abs(pair["distance"] - 3.0) <= 0.01
    assert pair["overlap_volume"] == 0.0


def test_wall_criterion_uses_the_measurement_path():
    host = _Host(_items())
    result = _execute(host, [{"kind": "wall_thickness", "value": 4, "mode": "min"}])
    payload = json.loads(result.content)
    assert payload["ok"] is True, payload
    criterion = payload["acceptance"]["criteria"][0]
    assert criterion["status"] == "passed"
    assert criterion["actual"] == 4.0
    assert host.recorded and host.recorded[-1]["ok"] is True


def test_wall_criterion_measures_the_named_object_not_the_thinnest_part():
    host = _Host(_items())
    result = _execute(host, [{
        "kind": "wall_thickness", "value": 5, "mode": "min", "object": "plate",
    }])
    payload = json.loads(result.content)
    assert payload["ok"] is True, payload
    criterion = payload["acceptance"]["criteria"][0]
    assert criterion["status"] == "passed"
    assert criterion["actual"] == 5.0
    assert "plate" in criterion["detail"]


def test_wall_criterion_on_a_missing_object_is_not_checked():
    host = _Host(_items())
    result = _execute(host, [{
        "kind": "wall_thickness", "value": 5, "mode": "min", "object": "ghost",
    }])
    payload = json.loads(result.content)
    assert result.is_error is True
    criterion = payload["acceptance"]["criteria"][0]
    assert criterion["status"] == "not_checked"
    assert "ghost" in criterion["detail"]


def test_clearance_criterion_measures_real_shapes():
    host = _Host(_items())
    result = _execute(host, [{
        "kind": "clearance", "between": ["plate", "pin"],
        "value": 3.0, "tolerance": 0.1,
    }])
    payload = json.loads(result.content)
    assert payload["ok"] is True, payload
    criterion = payload["acceptance"]["criteria"][0]
    assert criterion["status"] == "passed"
    assert criterion["actual"] == 3.0

    failing = _execute(host, [{
        "kind": "clearance", "between": ["plate", "pin"],
        "value": 0.5, "tolerance": 0.1,
    }])
    rejected = json.loads(failing.content)
    assert rejected["ok"] is False
    assert "clearance" in rejected["acceptance"]["failures"][0]


def test_missing_pair_is_not_checked_not_passed():
    host = _Host(_items())
    result = _execute(host, [{
        "kind": "clearance", "between": ["plate", "ghost"], "value": 0,
    }])
    payload = json.loads(result.content)
    assert result.is_error is True
    assert payload["error"] == "acceptance_incomplete"
    criterion = payload["acceptance"]["criteria"][0]
    assert criterion["status"] == "not_checked"
    assert "ghost" in criterion["detail"]
    assert "未检查" in payload["summary"]["text"]