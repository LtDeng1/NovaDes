# -*- coding: utf-8 -*-
"""Hole through/blind classification from local material at the openings.

A boss elsewhere on a stepped plate must not turn a through hole into a blind
hole; an unclassifiable end must report unknown instead of a confident guess.
"""
from __future__ import annotations

import pytest
from build123d import Box, Cylinder, Pos, Rot

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.drawing.features import extract_holes
from cq_editor.agent.drawing.hole_ends import classify_through
from cq_editor.agent.geometry import describe_objects


def _step_plate():
    base = Box(40, 20, 4)
    boss = Pos(-12, 0, 4) * Box(10, 10, 4)
    return (base + boss) - Pos(12, 0, 0) * Cylinder(3, 20)


def _counterbore():
    return (
        Box(30, 30, 6)
        - Cylinder(2, 20)
        - Pos(0, 0, 2) * Cylinder(4, 2)
    )


def test_distant_boss_does_not_make_a_through_hole_blind():
    holes = extract_holes([_step_plate()])
    assert len(holes) == 1
    hole = holes[0]
    assert hole.through is True
    assert hole.through_state == "through"
    assert hole.depth == pytest.approx(4.0)


def test_geometry_report_exposes_the_through_state():
    report = describe_objects([{"name": "plate", "shape": _step_plate()}])
    hole = report["objects"][0]["holes"][0]
    assert hole["through"] is True
    assert hole["through_state"] == "through"
    assert hole["through_label"] == "通孔"
    assert hole["depth"] == pytest.approx(4.0)


def test_flat_bottom_hole_is_blind():
    shape = Box(30, 30, 6) - Pos(0, 0, 1) * Cylinder(3, 4)
    hole = extract_holes([shape])[0]
    assert hole.through is False
    assert hole.through_state == "blind"
    assert hole.through_label == "盲孔"
    assert hole.depth == pytest.approx(4.0)


def test_counterbore_keeps_both_radii_and_stays_through():
    hole = extract_holes([_counterbore()])[0]
    assert hole.radii == pytest.approx((4.0, 2.0))
    assert hole.through is True
    assert hole.through_state == "through"
    assert hole.depth == pytest.approx(6.0)


def test_inclined_through_hole_is_classified_from_its_own_axis():
    shape = Box(50, 40, 4) - Rot(0, 30, 0) * Cylinder(3, 60)
    hole = extract_holes([shape])[0]
    assert hole.through is True
    assert hole.through_state == "through"
    assert hole.depth == pytest.approx(4.0 / 0.8660254, abs=1e-3)


def test_unreliable_ends_report_unknown(monkeypatch):
    import cq_editor.agent.drawing.features as features

    monkeypatch.setattr(features, "classify_through", lambda *args: None)
    shape = Box(20, 20, 4) - Cylinder(3, 10)
    hole = extract_holes([shape])[0]
    assert hole.through is None
    assert hole.through_state == "unknown"

    report = describe_objects([{"name": "plate", "shape": shape}])
    reported = report["objects"][0]["holes"][0]
    assert reported["through"] is None
    assert reported["through_state"] == "unknown"
    assert reported["through_label"] == "未确定"


def test_classifier_refuses_to_guess():
    class _BlockedAtBothEnds:
        def is_inside(self, point, tolerance=1e-6):
            return True

    class _Broken:
        def is_inside(self, point, tolerance=1e-6):
            raise RuntimeError("classifier unavailable")

    assert classify_through(
        _BlockedAtBothEnds(), (0, 0, 0), (0, 0, 1), -1.0, 1.0
    ) is None
    assert classify_through(
        _Broken(), (0, 0, 0), (0, 0, 1), -1.0, 1.0
    ) is None


def _unknown_hole_report():
    return {
        "objects": [
            {
                "name": "plate",
                "holes": [
                    {
                        "diameters": [6.0],
                        "center": [0.0, 0.0, 0.0],
                        "through": None,
                        "through_state": "unknown",
                        "depth": 4.0,
                    }
                ],
            }
        ],
        "totals": {"valid": True},
    }


def test_unknown_through_is_not_a_failed_hole_count():
    criteria, errors = parse_criteria([
        {"kind": "hole_diameter", "value": 6, "count": 1,
         "count_mode": "exact", "through": True},
    ])
    assert errors == []
    acceptance = evaluate_acceptance(_unknown_hole_report(), criteria)
    assert acceptance["ok"] is False
    assert acceptance["complete"] is False
    outcome = acceptance["criteria"][0]
    assert outcome["status"] == "not_checked"
    assert outcome["actual"]["unknown_through"] == 1
    assert "未确定" in outcome["detail"]


def test_known_through_holes_can_satisfy_an_at_least_requirement():
    report = _unknown_hole_report()
    report["objects"][0]["holes"].append(
        {"diameters": [6.0], "through": True, "through_state": "through",
         "depth": 4.0, "center": [10.0, 0.0, 0.0]}
    )
    criteria, _ = parse_criteria([
        {"kind": "hole_diameter", "value": 6, "count": 1,
         "count_mode": "at_least", "through": True},
    ])
    outcome = evaluate_acceptance(report, criteria)["criteria"][0]
    assert outcome["status"] == "passed"