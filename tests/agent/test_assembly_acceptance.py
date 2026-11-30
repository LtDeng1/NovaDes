# -*- coding: utf-8 -*-
"""The assembly eval must reject a shrunken, shifted, inverted cover.

The shipped ``two_part_clearance`` case used to check only the overall
bounding box and an unsigned pair distance.  A 12x10 cover placed below the
base and shifted 2 mm sideways therefore passed.  The wrong assembly is kept
here as a permanent counterexample, and the real criteria file is loaded so
the test cannot drift away from the eval corpus.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from build123d import Box, Pos

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.acceptance_measure import measure_for_acceptance
from cq_editor.agent.geometry import describe_objects
from evals.runner import measure_clearances, run_model

ROOT = Path(__file__).resolve().parents[2]
CASE = json.loads(
    (ROOT / "evals" / "prompt_acceptance.json").read_text(encoding="utf-8")
)["cases"]["two_part_clearance"]

CORRECT_SCRIPT = """\
from build123d import *
show_object(Box(40, 30, 6), name="base")
show_object(Pos(0, 0, 7) * Box(40, 30, 2), name="cover")
"""

# Counterexample from the bug report: both plates 12x10, cover shifted +2 mm
# in X and placed below the base.  Its overall Z size is still 11 mm and the
# unsigned distance is still 3 mm, so the old checks passed it.
WRONG_SCRIPT = """\
from build123d import *
show_object(Box(12, 10, 6), name="base")
show_object(Pos(2, 0, -7) * Box(12, 10, 2), name="cover")
"""


def _criteria():
    criteria, errors = parse_criteria(CASE["checks"])
    assert errors == []
    return criteria


def _run_script(tmp_path, script):
    (tmp_path / "assembly.py").write_text(script, encoding="utf-8")
    return run_model(
        {
            "file": "assembly.py",
            "checks": CASE["checks"],
            "clearances": CASE["clearances"],
        },
        tmp_path,
    )


def _assembly(base, cover):
    return [
        {"name": "base", "shape": base},
        {"name": "cover", "shape": cover},
    ]


def _criterion(result, kind):
    return next(
        item for item in result["acceptance"]["criteria"] if item["kind"] == kind
    )


def test_the_shipped_case_checks_each_part_and_the_gap_direction():
    criteria = _criteria()
    sizes = {
        (item.get("object"), item.get("axis"))
        for item in criteria
        if item.get("kind") == "object_size"
    }
    assert sizes == {
        ("base", 0), ("base", 1), ("base", 2),
        ("cover", 0), ("cover", 1), ("cover", 2),
    }
    offset = next(item for item in criteria if item["kind"] == "center_offset")
    assert offset["axes"] == [0, 1]
    directional = CASE["clearances"][0]
    assert (directional["axis"], directional["direction"]) == ("z", "positive")


def test_correct_assembly_passes_the_shipped_case(tmp_path):
    result = _run_script(tmp_path, CORRECT_SCRIPT)
    assert result["ok"] is True, result
    assert result["acceptance"]["failed"] == 0
    clearance = result["clearances"][0]
    assert clearance["actual"] == pytest.approx(3.0)
    assert clearance["passed"] is True


def test_the_wrong_assembly_counterexample_is_rejected(tmp_path):
    result = _run_script(tmp_path, WRONG_SCRIPT)
    assert result["ok"] is False

    failed_sizes = {
        (item["criterion"]["object"], item["criterion"]["axis"])
        for item in result["acceptance"]["criteria"]
        if item["kind"] == "object_size" and item["status"] == "failed"
    }
    assert failed_sizes == {
        ("base", 0), ("base", 1),
        ("cover", 0), ("cover", 1),
    }

    center = _criterion(result, "center_offset")
    assert center["status"] == "failed"
    assert center["actual"]["offsets"]["x"] == pytest.approx(2.0)
    assert center["actual"]["offsets"]["y"] == pytest.approx(0.0, abs=1e-6)

    clearance = result["clearances"][0]
    assert clearance["actual"] == pytest.approx(-3.0)
    assert clearance["passed"] is False


def test_overall_size_still_passes_so_the_per_part_checks_reject(tmp_path):
    result = _run_script(tmp_path, WRONG_SCRIPT)
    assert _criterion(result, "size")["status"] == "passed"


def test_agent_measurement_reports_signed_directional_clearance():
    criteria, errors = parse_criteria([{
        "kind": "clearance", "between": ["base", "cover"],
        "axis": "z", "direction": "positive",
        "value": 3.0, "tolerance": 0.1,
    }])
    assert errors == []
    assemblies = [
        (_assembly(Box(40, 30, 6), Pos(0, 0, 7) * Box(40, 30, 2)), 3.0),
        (_assembly(Box(12, 10, 6), Pos(2, 0, -7) * Box(12, 10, 2)), -3.0),
    ]
    for items, expected in assemblies:
        measured = measure_for_acceptance(items, pairs=[["base", "cover"]])
        report = describe_objects(items)
        report["assembly"] = measured["assembly"]
        outcome = evaluate_acceptance(report, criteria)
        checked = outcome["criteria"][0]
        assert checked["actual"] == pytest.approx(expected)
        assert checked["passed"] is (expected > 0)


def test_directional_clearance_requires_an_axis():
    criteria, errors = parse_criteria([{
        "kind": "clearance", "between": ["base", "cover"],
        "value": 3.0, "direction": "positive",
    }])
    assert criteria == []
    assert any("axis" in error for error in errors)


def test_unsigned_clearance_still_uses_the_closest_distance():
    items = _assembly(Box(12, 10, 6), Pos(2, 0, -7) * Box(12, 10, 2))
    measured = measure_clearances(items, [{
        "objects": ["base", "cover"], "value": 3.0, "tolerance": 0.1,
    }])
    assert measured[0]["distance"] == pytest.approx(3.0)
    assert measured[0]["actual"] == pytest.approx(3.0)
    assert measured[0]["passed"] is True