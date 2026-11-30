# -*- coding: utf-8 -*-
"""Extended acceptance semantics: wall, hole relations, assembly, features.

These tests pin the rule that an unmeasured requirement is ``not_checked`` and
that the task summary never turns it into a pass.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

from cq_editor.agent.acceptance import (
    evaluate_acceptance,
    parse_criteria,
    summarize_acceptance,
)
from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.tools.acceptance import CheckAcceptanceTool
from cq_editor.agent.tools.base import ToolRegistry

REPORT = {
    "objects": [
        {
            "name": "plate",
            "cylinder_radii": [3.0],
            "holes": [
                {"diameters": [6.0], "center": [10.0, 10.0, 0.0],
                 "through": True, "depth": 3.0},
                {"diameters": [6.0], "center": [30.0, 10.0, 0.0],
                 "through": True, "depth": 3.0},
            ],
        }
    ],
    "totals": {
        "object_count": 1,
        "solid_count": 1,
        "volume": 1_000.0,
        "area": 500.0,
        "valid": True,
        "bbox_size": [40.0, 20.0, 3.0],
        "min_wall": 3.0,
    },
    "assembly": {
        "pairs": [
            {"a": "plate", "b": "pin", "distance": 0.2, "overlap_volume": 0.0}
        ]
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
    def __init__(self, report):
        self.report = report
        self.recorded = []

    def inspect_geometry(self, names=None, meta=None):
        return dict(self.report)

    def record_acceptance(self, payload):
        self.recorded.append(payload)


def _execute(host, criteria, constraints=None):
    registry = ToolRegistry()
    registry.register(CheckAcceptanceTool())
    context = ToolContext(
        host, "", meta={"design_constraints": constraints or {}},
    )
    call = ToolCall(
        id="c1", name="check_acceptance", arguments={"criteria": criteria}
    )
    return registry.execute(call, context)


def test_parse_extended_kinds_and_labels():
    criteria, errors = parse_criteria([
        {"kind": "hole_position", "positions": [[10, 10, 0], [30, 10, 0]],
         "diameter": 6},
        {"kind": "hole_spacing", "value": 20, "diameter": 6},
        {"kind": "wall", "value": 3, "mode": "min"},
        {"kind": "assembly", "between": ["plate", "pin"], "value": 0.2},
        {"kind": "feature", "baseline": {"hole_count": 2,
                                         "hole_diameters": [6, 6]}},
    ])
    assert errors == []
    assert [item["kind"] for item in criteria] == [
        "hole_position",
        "hole_spacing",
        "wall_thickness",
        "clearance",
        "feature_preserved",
    ]
    assert criteria[0]["count"] == 2
    labels = [item["label"] for item in evaluate_acceptance(REPORT, criteria)["criteria"]]
    assert "孔位" in labels[0]
    assert "孔距" in labels[1]
    assert "壁厚" in labels[2]
    assert "间隙" in labels[3]
    assert "特征保持" in labels[4]


def test_wall_thickness_has_pass_fail_and_unchecked_states():
    passing, errors = parse_criteria([
        {"kind": "wall_thickness", "value": 3, "mode": "min"}
    ])
    assert errors == []
    assert evaluate_acceptance(REPORT, passing)["ok"] is True

    failing, _ = parse_criteria([
        {"kind": "wall_thickness", "value": 6, "mode": "min"}
    ])
    failed = evaluate_acceptance(REPORT, failing)
    assert failed["ok"] is False
    assert failed["criteria"][0]["status"] == "failed"

    no_wall = {**REPORT, "totals": {**REPORT["totals"], "min_wall": None}}
    unchecked = evaluate_acceptance(no_wall, passing)
    assert unchecked["ok"] is False
    assert unchecked["complete"] is False
    assert unchecked["criteria"][0]["status"] == "not_checked"
    assert "未检查" in unchecked["unchecked_details"][0]


def test_hole_position_and_spacing_detect_the_pattern():
    passing, errors = parse_criteria([
        {"kind": "hole_position", "positions": [[10, 10, 0], [30, 10, 0]],
         "diameter": 6},
        {"kind": "hole_spacing", "value": 20, "diameter": 6},
    ])
    assert errors == []
    assert evaluate_acceptance(REPORT, passing)["ok"] is True

    failing, _ = parse_criteria([
        {"kind": "hole_position", "positions": [[10, 10, 0], [50, 10, 0]],
         "diameter": 6},
    ])
    rejected = evaluate_acceptance(REPORT, failing)
    assert rejected["ok"] is False
    actual = rejected["criteria"][0]["actual"]
    assert actual["matched"] == 1 and actual["required"] == 2


def test_clearance_requires_a_real_assembly_measurement():
    passing, errors = parse_criteria([
        {"kind": "clearance", "between": ["plate", "pin"], "value": 0.2},
    ])
    assert errors == []
    assert evaluate_acceptance(REPORT, passing)["ok"] is True

    rejected = evaluate_acceptance(REPORT, [
        {**passing[0], "value": 0.5}
    ])
    assert rejected["ok"] is False

    missing = {key: value for key, value in REPORT.items() if key != "assembly"}
    unchecked = evaluate_acceptance(missing, passing)
    assert unchecked["ok"] is False
    assert unchecked["criteria"][0]["status"] == "not_checked"


def test_feature_preserved_reports_parameter_change_drift():
    criteria, errors = parse_criteria([
        {"kind": "feature_preserved", "baseline": {
            "hole_count": 2, "hole_diameters": [6, 6], "solid_count": 1,
        }}
    ])
    assert errors == []
    assert evaluate_acceptance(REPORT, criteria)["ok"] is True

    changed = {
        **REPORT,
        "objects": [{**REPORT["objects"][0], "holes": REPORT["objects"][0]["holes"][:1]}],
    }
    rejected = evaluate_acceptance(changed, criteria)
    assert rejected["ok"] is False
    deltas = rejected["criteria"][0]["actual"]
    assert deltas["hole_count"]["kept"] is False


def test_task_summary_lists_unchecked_requirements_and_blocks_completion():
    criteria, _ = parse_criteria([
        {"kind": "hole_diameter", "value": 6, "count": 2, "count_mode": "exact",
         "through": True},
        {"kind": "wall_thickness", "value": 3, "mode": "min"},
    ])
    acceptance = evaluate_acceptance(REPORT, criteria)
    constraints = {
        "units": "mm",
        "dimensions": [
            {"label": "孔距", "value": "20", "unit": "mm"},
            {"label": "厚", "value": "3", "unit": "mm"},
        ],
    }
    summary = summarize_acceptance(acceptance, constraints)
    assert summary["complete"] is False
    assert summary["ok"] is False
    assert "2 个 Ø6 通孔：通过" in summary["text"]
    assert "壁厚 不小于 3：通过" in summary["text"]
    assert "孔距=20 mm：未检查" in summary["text"]
    assert "未检查不等于符合要求" in summary["text"]


def test_tool_returns_the_summary_and_marks_incomplete_as_error():
    host = _Host(REPORT)
    result = _execute(
        host,
        [{"kind": "hole_diameter", "value": 6, "count": 2,
          "count_mode": "exact", "through": True}],
        {"dimensions": [{"label": "孔距", "value": "20", "unit": "mm"}]},
    )
    payload = json.loads(result.content)
    assert result.is_error is True
    assert payload["ok"] is False
    assert payload["error"] == "acceptance_incomplete"
    assert payload["acceptance"]["ok"] is True
    assert payload["summary"]["complete"] is False
    assert payload["summary"]["unchecked"] == 1
    assert "孔距=20 mm：未检查" in payload["summary"]["text"]
    assert host.recorded and host.recorded[-1]["ok"] is False


def test_tool_records_a_complete_acceptance_for_the_status_badge():
    host = _Host(REPORT)
    result = _execute(
        host,
        [{"kind": "wall_thickness", "value": 3, "mode": "min"}],
        {"dimensions": [{"label": "厚", "value": "3", "unit": "mm"}]},
    )
    payload = json.loads(result.content)
    assert result.is_error is False
    assert payload["summary"]["complete"] is True
    recorded = host.recorded[-1]
    assert recorded["ok"] is True
    assert recorded["model_version"]["model_revision"] == "r1"
    assert "壁厚" in recorded["summary"]["text"]


class _ChatLog:
    def __init__(self):
        self.notices = []

    def append_notice(self, text, kind):
        self.notices.append((text, kind))


def test_presenter_mirrors_the_task_summary_into_the_chat():
    from cq_editor.widgets.ai_presenter_events import PresenterEventMixin

    mixin = PresenterEventMixin.__new__(PresenterEventMixin)
    mixin.panel = SimpleNamespace(chat_view=_ChatLog())
    payload = {
        "ok": False,
        "summary": {
            "complete": False,
            "text": "2 个 Ø6 通孔：通过；孔距：未检查（未检查不等于符合要求）",
        },
    }
    mixin._maybe_acceptance_summary("check_acceptance", json.dumps(payload))
    text, kind = mixin.panel.chat_view.notices[0]
    assert kind == "warning"
    assert "验收摘要" in text and "孔距" in text
    assert "未检查项不等于符合要求" in text