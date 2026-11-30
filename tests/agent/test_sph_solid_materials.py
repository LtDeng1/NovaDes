# -*- coding: utf-8 -*-
"""Solid strength-model presets: resolve, overrides and deck cards (unit)."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.solid_materials import (
    SOLID_PRESETS,
    is_solid_material,
    resolve_solid_material,
    solid_material_cards,
    solid_preset_names,
)


def test_preset_names_and_membership():
    names = solid_preset_names()
    assert names == sorted(SOLID_PRESETS)
    assert {"steel_4340", "aluminum_6061", "elastic_steel", "elastic_aluminum"} <= set(names)
    assert is_solid_material("steel_4340")
    assert is_solid_material("  Elastic_Steel ")
    assert not is_solid_material("water")
    assert not is_solid_material(None)


def test_resolve_johnson_cook_defaults():
    r = resolve_solid_material("steel_4340")
    assert r["name"] == "steel_4340" and r["model"] == "johnson_cook"
    assert r["rho"] == 7850.0
    assert len(r["cMat"]) == 16
    assert r["cMat"][0] == 77e9  # shear modulus G
    assert r["cMat"][1] == 792e6  # yield A
    assert r["cMat"][10] == 0  # damage_flag off
    assert len(r["eos"]) == 6
    assert r["eos"][0] == 4569.0  # c0


def test_resolve_plastic_kinematic_elastic():
    r = resolve_solid_material("elastic_steel")
    assert r["model"] == "plastic_kinematic"
    assert len(r["cMat"]) == 8
    assert r["cMat"][0] == 200e9  # E
    assert r["cMat"][2] == 1e30  # sigma_y -> elastic only
    assert r["eos"] is None  # no EOS for plastic_kinematic


def test_resolve_unknown_raises():
    with pytest.raises(SphError, match="未知固体材料"):
        resolve_solid_material("unobtainium")


def test_override_rho_and_cmat():
    r = resolve_solid_material("steel_4340", {"rho": 8000.0, "cMat": [1.0] * 16})
    assert r["rho"] == 8000.0
    assert r["cMat"] == [1.0] * 16
    assert r["eos"] == SOLID_PRESETS["steel_4340"]["eos"]  # untouched


def test_override_eos():
    r = resolve_solid_material("steel_4340", {"eos": [5000, 1.5, 0, 0, 2.0, 0.4]})
    assert r["eos"] == [5000.0, 1.5, 0.0, 0.0, 2.0, 0.4]


def test_override_bad_rho_raises():
    with pytest.raises(SphError, match="rho"):
        resolve_solid_material("steel_4340", {"rho": -1})


def test_override_wrong_cmat_length_raises():
    with pytest.raises(SphError, match="16 元数组"):
        resolve_solid_material("steel_4340", {"cMat": [1.0] * 8})
    with pytest.raises(SphError, match="8 元数组"):
        resolve_solid_material("elastic_steel", {"cMat": [1.0] * 16})


def test_override_nonfinite_cmat_raises():
    bad = [1.0] * 16
    bad[3] = float("nan")
    with pytest.raises(SphError, match="有限数值"):
        resolve_solid_material("steel_4340", {"cMat": bad})


def test_override_eos_on_plastic_kinematic_raises():
    with pytest.raises(SphError, match="不需要 EOS"):
        resolve_solid_material("elastic_steel", {"eos": [1, 2, 3, 4, 5, 6]})


def test_override_non_dict_raises():
    with pytest.raises(SphError, match="solid_overrides"):
        resolve_solid_material("steel_4340", [1, 2, 3])


def test_cards_johnson_cook_two_cmat_lines_and_eos():
    lines = solid_material_cards(resolve_solid_material("steel_4340"))
    assert lines[0] == "%material" and lines[1] == "1"
    assert lines[2] == " $mat_johnson_cook"
    head = lines[3].split(", ")
    assert len(head) == 10  # mid + rho + cMat[:8]
    assert head[0] == "1" and head[1] == "7850"
    tail = lines[4].split(", ")
    assert len(tail) == 8  # cMat[8:]
    assert lines[5] == "%eos" and lines[6] == "1"
    assert lines[7] == " $eos_mie_gruneisen"
    assert len(lines[8].split(", ")) == 7  # eid + 6 eos


def test_cards_plastic_kinematic_single_line_no_eos():
    lines = solid_material_cards(resolve_solid_material("elastic_steel"))
    assert lines[2] == " $mat_plastic_kinematic"
    assert len(lines[3].split(", ")) == 10
    assert lines[4] == "%eos" and lines[5] == "0"
    assert len(lines) == 6  # no second cMat line, no EOS block


def test_cards_custom_ids():
    lines = solid_material_cards(resolve_solid_material("steel_4340"), mid=3, eid=5)
    assert lines[3].split(", ")[0] == "3"
    assert lines[8].split(", ")[0] == "5"