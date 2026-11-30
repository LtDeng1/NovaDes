# -*- coding: utf-8 -*-
"""Full-part analysis orchestration, dispatch and tool schema."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from build123d import Box

from cq_editor.agent.fea import analysis, analysis_part
from cq_editor.agent.fea.netgen_mesh import netgen_available
from cq_editor.agent.tools.fea import RunFeaTool

import pytest

STUDY = {
    "fixtures": [{"faces": ["object:beam/face:5"], "type": "fixed"}],
    "loads": [
        {
            "faces": ["object:beam/face:6"],
            "type": "force",
            "vector_N": [0, 0, -100],
        }
    ],
    "mesh": {"size_mm": 8},
    "material": "steel",
}


def _items():
    return [{"name": "beam", "shape": Box(60, 20, 10)}]


def test_analyze_fea_dispatches_modes(monkeypatch):
    seen = {}

    def fake_part(items, options, root, cancel):
        seen["part"] = (items, options, root, cancel)
        return {"ok": True, "mode": "part"}

    def fake_beam(items, options, root, cancel):
        seen["beam"] = (items, options, root, cancel)
        return {"ok": True, "mode": "beam"}

    monkeypatch.setattr(analysis_part, "analyze_part", fake_part)
    monkeypatch.setattr(analysis, "analyze_cantilever", fake_beam)

    assert analysis.analyze_fea(_items(), {"mode": "part"}, "root")["mode"] == "part"
    assert analysis.analyze_fea(_items(), {"mode": "full"}, "root")["mode"] == "part"
    assert analysis.analyze_fea(_items(), {"mode": "assembly"}, "root")["mode"] == "part"
    assert analysis.analyze_fea(_items(), {}, "root")["mode"] == "beam"
    assert analysis.analyze_fea(_items(), {"mode": "cantilever"}, "root")["mode"] == "beam"
    invalid = analysis.analyze_fea(_items(), {"mode": "nope"}, "root")
    assert invalid["error"] == "invalid_mode"
    assert seen["part"][0][0]["name"] == "beam"
    assert seen["part"][1] == {"mode": "assembly"}


def test_tool_schema_offers_beam_and_part_modes():
    parameters = RunFeaTool.spec.parameters
    properties = parameters["properties"]
    assert "mode" in properties and "study" in properties
    assert properties["study"]["type"] == ["object", "string"]
    assert "part" in properties
    assert parameters["additionalProperties"] is False


@pytest.mark.skipif(not netgen_available(), reason="netgen is not installed")
def test_part_analysis_stops_after_writing_a_deck_without_ccx(tmp_path, monkeypatch):
    monkeypatch.setattr(analysis_part, "find_solver", lambda explicit="", plugins=(): "")
    result = analysis_part.analyze_part(
        _items(),
        {"mode": "part", "study": STUDY},
        tmp_path,
    )

    assert result["ok"] is True
    assert result["available"] is False
    assert result["status"] == "not_available"
    assert result["checked"] is False
    assert result["mode"] == "part"
    assert result["mesh"]["nodes"] > 0
    assert result["mesh"]["elements"] > 0
    assert result["mesh"]["parts"] == ["object:beam"]
    assert result["material"][0]["id"] == "steel"
    assert result["study"]["material"]["id"] == "steel"
    deck = tmp_path / result["deck"]
    text = deck.read_text(encoding="ascii")
    assert "*ELEMENT, TYPE=C3D10" in text
    assert "*BOUNDARY" in text
    assert "*CLOAD" in text
    assert "CalculiX" in result["install_hint"]
    assert any("线性静态" in note for note in result["notes"])


def test_part_analysis_validates_part_study_and_netgen(tmp_path, monkeypatch):
    missing = analysis_part.analyze_part(_items(), {"part": "other"}, tmp_path)
    assert missing["error"] == "part_not_found"

    invalid = analysis_part.analyze_part(
        _items(), {"study": {"fixtures": []}}, tmp_path
    )
    assert invalid["error"] == "invalid_study"
    assert "fixtures" in invalid["message"]

    monkeypatch.setattr(analysis_part, "netgen_available", lambda: False)
    absent = analysis_part.analyze_part(
        _items(), {"study": STUDY}, tmp_path
    )
    assert absent["ok"] is True
    assert absent["available"] is False
    assert absent["status"] == "not_available"
    assert "netgen" in absent["install_hint"]


@pytest.mark.skipif(not netgen_available(), reason="netgen is not installed")
def test_part_analysis_rejects_a_study_file_outside_the_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "study.json"
    outside.write_text("{}", encoding="utf-8")

    result = analysis_part.analyze_part(
        _items(), {"study": str(outside)}, workspace
    )

    assert result["error"] == "invalid_study"
    assert "工作区" in result["message"]


@pytest.mark.skipif(not netgen_available(), reason="netgen is not installed")
def test_part_analysis_reports_a_solver_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(
        analysis_part, "find_solver", lambda explicit="", plugins=(): "ccx"
    )
    monkeypatch.setattr(
        analysis_part,
        "run_deck",
        lambda *args, **kwargs: {
            "ok": False,
            "returncode": 2,
            "stderr_tail": "ERROR in e_c3d",
        },
    )
    result = analysis_part.analyze_part(
        _items(), {"study": STUDY}, tmp_path
    )

    assert result["ok"] is False
    assert result["error"] == "solver_failed"
    assert result["available"] is True
    assert result["status"] == "failed"
    assert result["returncode"] == 2
    assert (tmp_path / result["deck"]).is_file()


@pytest.mark.skipif(not netgen_available(), reason="netgen is not installed")
def test_part_analysis_marks_a_failed_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(
        analysis_part, "find_solver", lambda explicit="", plugins=(): "ccx"
    )
    monkeypatch.setattr(
        analysis_part,
        "run_deck",
        lambda *args, **kwargs: {"ok": True, "returncode": 0},
    )
    monkeypatch.setattr(analysis_part, "read_dat", lambda path: {})
    monkeypatch.setattr(
        analysis_part,
        "build_outcome",
        lambda *args, **kwargs: SimpleNamespace(
            summary={
                "max_von_mises_mpa": 300.0,
                "checks": [],
                "findings": [{"severity": "error", "code": "yields"}],
            }
        ),
    )
    result = analysis_part.analyze_part(
        _items(), {"study": STUDY}, tmp_path
    )

    assert result["ok"] is True
    assert result["available"] is True
    assert result["status"] == "failed"
    assert result["max_von_mises_mpa"] == 300.0
    assert result["solver"] == "ccx"
    assert Path(result["deck"]).is_absolute() is False