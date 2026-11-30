# -*- coding: utf-8 -*-
"""DFM measurements, process rules and the ``check_dfm`` tool (P1)."""
from __future__ import annotations

import json
import threading

import pytest
from build123d import Box, Location

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.dfm import check_dfm
from cq_editor.agent.dfm.measure import measure_overhang, sampled_wall
from cq_editor.agent.tools.dfm import CheckDfmTool
from cq_editor.agent.tools.registry import build_default_registry


def _items(shape, name="part"):
    return [{"name": name, "type": "Part", "shape": shape}]


def _rule(report, name):
    return next(item for item in report["findings"] if item["rule"] == name)


def test_sampled_wall_measures_a_plate_and_a_hollow_tube():
    plate = sampled_wall(Box(40, 40, 4))
    assert plate["min"] == pytest.approx(4.0)

    tube = Box(40, 40, 20) - Box(36, 36, 20)
    wall = sampled_wall(tube)
    assert wall["min"] == pytest.approx(2.0)


def test_cnc_min_wall_passes_and_fails_with_a_real_measurement():
    items = _items(Box(40, 40, 4))
    passed = check_dfm(items, "cnc", {"min_wall": 3})
    assert passed["ok"] is True
    assert passed["has_failures"] is False
    finding = _rule(passed, "cnc.min_wall")
    assert finding["status"] == "pass"
    assert finding["value"] == pytest.approx(4.0)
    assert finding["limit"] == pytest.approx(3.0)
    assert "cnc.tool_access" in passed["not_checked"]

    failed = check_dfm(items, "cnc", {"min_wall": 5})
    assert failed["has_failures"] is True
    assert "cnc.min_wall" in failed["failed"]
    assert _rule(failed, "cnc.min_wall")["status"] == "fail"


def test_sheet_thickness_uses_the_declared_tolerance():
    items = _items(Box(40, 40, 4))
    passed = check_dfm(items, "sheet", {"thickness": 4, "tolerance": 0.1})
    assert _rule(passed, "sheet.thickness")["status"] == "pass"
    failed = check_dfm(items, "sheet", {"thickness": 6, "tolerance": 0.1})
    assert _rule(failed, "sheet.thickness")["status"] == "fail"
    assert "sheet.hole_to_bend" in failed["not_checked"]


def test_printing_overhang_excludes_the_build_plate_and_flags_a_step():
    flat = measure_overhang(Box(40, 40, 4))
    assert flat["fraction"] == pytest.approx(0.0)
    assert flat["build_plate_area"] > 0

    stepped = Box(40, 40, 4) + Box(40, 40, 4).moved(Location((0, 0, 20)))
    over = measure_overhang(stepped)
    assert over["fraction"] > 0.1

    report = check_dfm(_items(stepped), "printing", {})
    status = _rule(report, "printing.overhang")["status"]
    assert status in ("warning", "fail")
    assert "printing.hole_compensation" in report["not_checked"]


def test_unmeasured_rules_are_not_checked_not_passed():
    report = check_dfm(_items(Box(10, 10, 10)), "molding", {})
    assert "molding.draft" in report["not_checked"]
    assert "molding.undercut" in report["not_checked"]
    assert "molding.draft" not in report["passed"]
    assert report["disclaimer"]


def test_unknown_process_is_an_error_and_cancellation_is_reported():
    unknown = check_dfm(_items(Box(1, 1, 1)), "welding")
    assert unknown["ok"] is False
    assert unknown["error"] == "unknown_process"

    cancel = threading.Event()
    cancel.set()
    cancelled = check_dfm(_items(Box(1, 1, 1)), "cnc", cancel=cancel)
    assert cancelled["ok"] is False and cancelled["cancelled"] is True


class _Cad:
    def geometry_input(self, names=None, meta=None):
        return {
            "ok": True,
            "items": _items(Box(40, 40, 4)),
            "model_version": {"model_revision": "r1", "model_current": True},
        }


def test_check_dfm_tool_uses_the_sync_host_path():
    tool = CheckDfmTool()
    result = tool.run(
        {"process": "cnc", "options": {"min_wall": 3}},
        ToolContext(_Cad(), "", meta={"call_id": "c1"}),
    )
    payload = json.loads(result.content)
    assert result.is_error is False
    assert payload["process"] == "cnc"
    assert payload["summary"]["passed"] >= 1
    assert payload["model_version"]["model_revision"] == "r1"
    assert "disclaimer" in payload


def test_check_dfm_is_registered_as_a_service_tool():
    tool = build_default_registry().get("check_dfm")
    assert tool is not None
    assert tool.spec.execution.value == "service"