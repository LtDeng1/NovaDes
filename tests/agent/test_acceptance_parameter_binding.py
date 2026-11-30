# -*- coding: utf-8 -*-
"""Design-parameter criteria must bind value, target part and tolerance."""
from __future__ import annotations

import json

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.acceptance_summary import summarize_acceptance
from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.tools.acceptance import CheckAcceptanceTool


REPORT = {
    "objects": [
        {
            "name": "plate",
            "bbox": {"min": [-50, -25, 0], "max": [50, 25, 10],
                     "size": [100.0, 50.0, 10.0]},
        },
        {
            "name": "pin",
            "bbox": {"min": [0, 0, 0], "max": [6, 6, 10],
                     "size": [6.0, 6.0, 10.0]},
        },
    ],
    "totals": {
        "object_count": 2,
        "solid_count": 2,
        "bbox_size": [100.0, 50.0, 10.0],
        "valid": True,
    },
    "truncated": False,
    "model_version": {
        "script_revision": "r1",
        "model_revision": "r1",
        "model_current": True,
        "version_verified": True,
    },
}


class _Host:
    def inspect_geometry(self, names=None, meta=None):
        return {**REPORT, "ok": True}


def _run(criteria, dimensions, names=None):
    context = ToolContext(
        _Host(),
        "",
        meta={"design_constraints": {"dimensions": dimensions}},
    )
    arguments = {"criteria": criteria}
    if names is not None:
        arguments["names"] = names
    result = CheckAcceptanceTool().run(arguments, context)
    return result, json.loads(result.content)


def test_explicit_object_selects_the_scoped_parameter_row():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "object": "pin"}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["criterion"]["object"] == "pin"
    assert item["origin"]["object"] == "pin"
    assert item["actual"] == 6.0
    assert item["status"] == "passed"


def test_object_can_use_an_unscoped_parameter_row():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "object": "plate"}],
        [{"label": "length", "value": "100", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["actual"] == 100.0
    assert item["origin"]["object"] == "plate"


def test_scope_and_object_must_not_name_different_parts():
    result, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length",
          "scope": "pin", "object": "plate"}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm"}],
    )
    assert result.is_error
    assert payload["error"] == "invalid_criteria"
    assert "scope 与 object 不一致" in payload["message"]


def test_scoped_parameter_measures_the_named_part_not_the_assembly():
    result, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "scope": "pin"}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["kind"] == "object_size"
    assert item["target"] == 6.0
    assert item["actual"] == 6.0
    assert item["status"] == "passed"
    assert payload["summary"]["complete"] is True
    assert not result.is_error
    assert payload["totals"]["bbox_size"] == [100.0, 50.0, 10.0]


def test_scope_and_object_together_are_reported_in_origin():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length",
          "scope": "pin", "object": "pin"}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["origin"]["parameter"] == "length"
    assert item["origin"]["object"] == "pin"
    assert item["origin"]["scope"] == "pin"
    assert item["origin"]["parameter_value"] == 6.0
    assert item["actual"] == 6.0
    assert "参数 length" in item["label"]
    assert "目标零件 pin" in item["detail"]


def test_missing_target_object_is_not_checked_instead_of_global():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "scope": "ghost"}],
        [{"scope": "ghost", "label": "length", "value": "6", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["status"] == "not_checked"
    assert item["actual"] is None
    assert payload["ok"] is False


def test_explicit_tolerance_survives_when_the_parameter_table_has_none():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "scope": "pin",
          "tolerance": 0.5}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["tolerance"] == 0.5
    assert item["origin"]["tolerance_source"] == "criterion"


def test_saved_parameter_tolerance_overrides_the_caller_value():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "scope": "pin",
          "tolerance": 0.5}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm",
          "tolerance": "0.02"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["tolerance"] == 0.02
    assert item["origin"]["tolerance_source"] == "parameter"


def test_default_tolerance_is_reported_when_nobody_supplied_one():
    _, payload = _run(
        [{"kind": "size", "axis": "x", "parameter": "length", "scope": "pin"}],
        [{"scope": "pin", "label": "length", "value": "6", "unit": "mm"}],
    )
    item = payload["acceptance"]["criteria"][0]
    assert item["tolerance"] == 0.01
    assert item["origin"]["tolerance_source"] == "default"


def test_summary_does_not_credit_another_part_with_the_same_size():
    criteria, errors = parse_criteria([
        {"kind": "object_size", "object": "plate", "axis": "x",
         "value": 6, "tolerance": 0.01},
    ])
    assert not errors
    acceptance = evaluate_acceptance(REPORT, criteria)
    summary = summarize_acceptance(acceptance, {"dimensions": [
        {"scope": "pin", "label": "length", "value": "6", "unit": "mm"},
    ]})
    assert summary["complete"] is False
    assert "pin length=6 mm" in summary["text"]
    assert "未检查" in summary["text"]


def test_summary_credits_a_measurement_on_the_scoped_part():
    criteria, errors = parse_criteria([
        {"kind": "object_size", "object": "pin", "axis": "x",
         "value": 6, "tolerance": 0.01},
    ])
    assert not errors
    acceptance = evaluate_acceptance(REPORT, criteria)
    summary = summarize_acceptance(acceptance, {"dimensions": [
        {"scope": "pin", "label": "length", "value": "6", "unit": "mm"},
    ]})
    assert summary["complete"] is True
    assert not summary["unchecked_requirements"]


def test_summary_allows_an_overall_check_on_a_single_part():
    criteria = [
        {"kind": "size", "axis": "x", "value": 100, "tolerance": 0.01},
    ]
    dimensions = [
        {"scope": "安装板", "label": "length", "value": "100", "unit": "mm"},
    ]
    _, assembly = _run(criteria, dimensions)
    assert assembly["summary"]["complete"] is False

    class SinglePartHost:
        def inspect_geometry(self, names=None, meta=None):
            return {
                **REPORT, "objects": REPORT["objects"][:1],
                "totals": {**REPORT["totals"], "object_count": 1, "solid_count": 1},
            }

    context = ToolContext(
        SinglePartHost(), "", meta={"design_constraints": {"dimensions": dimensions}},
    )
    outcome = CheckAcceptanceTool().run({"criteria": criteria}, context)
    assert json.loads(outcome.content)["summary"]["complete"] is True


def test_combined_dimensions_need_evidence_on_each_axis_even_at_equal_sizes():
    dimensions = [{"label": "尺寸", "value": "6×6×10", "unit": "mm", "scope": "pin"}]
    checks = [
        {"kind": "object_size", "object": "pin", "axis": axis, "value": value}
        for axis, value in zip("xyz", (6, 6, 10))
    ]
    _, partial = _run(checks[1:], dimensions)
    assert partial["ok"] is False
    assert partial["summary"]["unchecked"] == 1
    assert "pin X 向长=6 mm" in partial["summary"]["text"]
    assert partial["summary"]["unchecked_criteria"][0]["object"] == "pin"
    _, complete = _run(checks, dimensions)
    assert complete["ok"] is True


def test_a_passing_check_with_looser_tolerance_does_not_cover_the_requirement():
    dimensions = [
        {"scope": "pin", "label": "厚度", "value": "6", "unit": "mm", "tolerance": "0.1"},
    ]
    check = {"kind": "object_size", "object": "pin", "axis": "x", "value": 6}
    _, loose = _run([{**check, "tolerance": 0.2}], dimensions)
    assert loose["acceptance"]["ok"] is True
    assert loose["summary"]["unchecked"] == 1
    assert loose["ok"] is False
    _, precise = _run([{**check, "tolerance": 0.1}], dimensions)
    assert precise["ok"] is True
