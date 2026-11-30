# -*- coding: utf-8 -*-
"""Optional CalculiX FEA adapter and equivalent-beam analysis (P3)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from build123d import Box

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.fea import analysis
from cq_editor.agent.fea.beam import generate_cantilever_deck
from cq_editor.agent.fea.calculix import (
    FeaError,
    find_solver,
    parse_dat,
    plugin_solver_candidates,
)
from cq_editor.agent.tools.fea import RunFeaTool


def test_deck_has_a_structured_hex_mesh_and_boundary_sets(tmp_path):
    target = tmp_path / "beam.inp"
    mesh = generate_cantilever_deck(
        target,
        length=100,
        width=20,
        height=10,
        nx=4,
        ny=2,
        nz=2,
        load_n=-50,
        direction="z",
        youngs_mpa=210000,
        poisson=0.3,
    )
    text = target.read_text(encoding="ascii")
    lines = text.splitlines()

    assert mesh["nodes"] == 5 * 3 * 3
    assert mesh["elements"] == 4 * 2 * 2
    assert mesh["fixed_nodes"] == 3 * 3
    assert mesh["load_node"] > 0
    assert "*ELEMENT, TYPE=C3D8, ELSET=EALL" in text
    assert "*MATERIAL, NAME=STEEL" in text
    assert "*ELASTIC\n210000.000000, 0.300000" in text
    assert "*CLOAD" in text
    assert "{}, 3, -50.000000".format(mesh["load_node"]) in lines
    assert "*NODE PRINT, NSET=NALL" in text
    assert "*END STEP" in text


def test_deck_validation_rejects_bad_input(tmp_path):
    with pytest.raises(FeaError):
        generate_cantilever_deck(tmp_path / "x.inp", 0, 10, 10)
    with pytest.raises(FeaError):
        generate_cantilever_deck(tmp_path / "x.inp", 10, 10, 10, direction="w")
    with pytest.raises(FeaError):
        generate_cantilever_deck(tmp_path / "x.inp", 10, 10, 10, nx=0)
    with pytest.raises(FeaError):
        generate_cantilever_deck(tmp_path / "x.inp", 10, 10, 10, load_n=0)
    with pytest.raises(FeaError):
        generate_cantilever_deck(tmp_path / "x.inp", 10, 10, 10, poisson=0.5)


def test_parse_dat_reads_displacement_and_von_mises(tmp_path):
    dat = tmp_path / "beam.dat"
    dat.write_text(
        "\n".join(
            [
                " displacements (vx,vy,vz) for set NALL and time 1.0",
                "",
                "         1  1.000000E+00  2.000000E+00  2.000000E+00",
                "         2  0.000000E+00  0.000000E+00  0.000000E+00",
                "",
                " stresses (elem, integ.pnt.,sxx,syy,szz,sxy,sxz,syz) for set EALL",
                "         1   1  1.000000E+02  0.000000E+00  0.000000E+00"
                "  0.000000E+00  0.000000E+00  0.000000E+00",
            ]
        ),
        encoding="utf-8",
    )

    result = parse_dat(dat)
    assert result["found"] is True
    assert result["max_displacement_mm"] == pytest.approx(3.0)
    assert result["max_von_mises_mpa"] == pytest.approx(100.0)
    assert result["node_count"] == 2
    assert result["stress_samples"] == 1
    assert parse_dat(tmp_path / "missing.dat")["found"] is False


def test_analysis_reports_not_available_without_a_solver(tmp_path, monkeypatch):
    monkeypatch.setattr(
        analysis, "find_solver", lambda explicit="", plugins=(): ""
    )
    result = analysis.analyze_cantilever(
        [{"name": "beam", "shape": Box(100, 20, 10)}],
        {"load_n": 50},
        tmp_path,
    )

    assert result["ok"] is True
    assert result["available"] is False
    assert result["status"] == "not_available"
    assert result["mesh"]["nodes"] > 0
    assert (tmp_path / result["deck"]).is_file()
    assert "CalculiX" in result["install_hint"]


def test_analysis_computes_a_safety_factor_with_a_solver(tmp_path, monkeypatch):
    monkeypatch.setattr(
        analysis, "find_solver", lambda explicit="", plugins=(): "ccx"
    )
    monkeypatch.setattr(
        analysis,
        "run_deck",
        lambda *args, **kwargs: {
            "ok": True,
            "max_displacement_mm": 0.25,
            "max_von_mises_mpa": 100.0,
            "node_count": 20,
            "stress_samples": 8,
        },
    )
    result = analysis.analyze_cantilever(
        [{"name": "beam", "shape": Box(100, 20, 10)}],
        {"load_n": 50, "yield_mpa": 235},
        tmp_path,
    )

    assert result["ok"] is True
    assert result["available"] is True
    assert result["status"] == "passed"
    assert result["safety_factor"] == pytest.approx(2.35)
    assert result["max_displacement_mm"] == 0.25

    failed = analysis.analyze_cantilever(
        [{"name": "beam", "shape": Box(100, 20, 10)}],
        {"yield_mpa": 50},
        tmp_path,
    )
    assert failed["status"] == "failed"


def test_analysis_validates_the_part_and_dimensions(tmp_path, monkeypatch):
    monkeypatch.setattr(
        analysis, "find_solver", lambda explicit="", plugins=(): ""
    )
    missing = analysis.analyze_cantilever(
        [{"name": "other", "shape": Box(10, 10, 10)}],
        {"part": "beam"},
        tmp_path,
    )
    assert missing["error"] == "part_not_found"

    invalid = analysis.analyze_cantilever(
        [{"name": "beam", "shape": Box(10, 10, 10)}],
        {"length": -1},
        tmp_path,
    )
    assert invalid["error"] == "invalid_request"


def test_plugin_solver_candidates_use_env_then_executable(
    tmp_path, monkeypatch
):
    env_path = tmp_path / "env-ccx"
    env_path.write_text("", encoding="utf-8")
    monkeypatch.setenv("NOVADES_TEST_CCX", str(env_path))
    plugins = [
        {"env_var": "NOVADES_TEST_CCX", "executable": "ccx"},
        {"executable": "calculix"},
        {"env_var": "NOVADES_MISSING_CCX"},
    ]

    assert plugin_solver_candidates(plugins) == [
        str(env_path),
        "ccx",
        "calculix",
    ]
    assert plugin_solver_candidates([None, "bad"]) == []


def test_find_solver_prefers_explicit_then_plugin_then_env(
    tmp_path, monkeypatch
):
    explicit = tmp_path / "explicit-ccx"
    plugin = tmp_path / "plugin-ccx"
    env = tmp_path / "env-ccx"
    for path in (explicit, plugin, env):
        path.write_text("", encoding="utf-8")
    monkeypatch.setenv("NOVADES_CCX", str(env))

    assert find_solver(str(explicit), [{"executable": str(plugin)}]) == str(
        explicit.resolve()
    )
    assert find_solver("", [{"executable": str(plugin)}]) == str(
        plugin.resolve()
    )
    assert find_solver("") == str(env.resolve())


def test_analysis_passes_plugin_candidates_to_the_solver(tmp_path, monkeypatch):
    seen = {}

    def fake_find(explicit="", plugins=()):
        seen["plugins"] = list(plugins)
        return ""

    monkeypatch.setattr(analysis, "find_solver", fake_find)
    result = analysis.analyze_cantilever(
        [{"name": "beam", "shape": Box(100, 20, 10)}],
        {"plugin_solvers": [{"executable": "ccx"}]},
        tmp_path,
    )

    assert result["status"] == "not_available"
    assert seen["plugins"] == [{"executable": "ccx"}]


def test_run_fea_tool_uses_the_service_lane():
    class Service:
        def run_fea(self, host, options, meta, cancel):
            return {
                "ok": True,
                "available": False,
                "status": "not_available",
                "checked": False,
                "options": options,
            }

    context = ToolContext(
        SimpleNamespace(), "D:/ws", service=Service(),
        meta={"workspace_id": "D:/ws"},
    )
    result = RunFeaTool().run({"load_n": 250}, context)
    data = json.loads(result.content)

    assert result.is_error is False
    assert data["status"] == "not_available"
    assert data["checked"] is False
    assert data["options"]["load_n"] == 250