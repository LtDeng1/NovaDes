# -*- coding: utf-8 -*-
"""Solid deck assembly + geometry-study solid/velocity validation (unit)."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.sph.deck_solid import generate_solid_deck
from cq_editor.agent.sph.geometry_study import parse_geometry_study
from cq_editor.agent.sph.solid_materials import resolve_solid_material


def _points():
    axes = [np.array([-0.008, -0.004, 0.0, 0.004, 0.008])] * 3
    grid = np.meshgrid(*axes, indexing="ij")
    return np.column_stack([g.ravel() for g in grid])  # 125


def _study(**kw):
    base = {"spacing_m": 0.004, "solid": "elastic_steel", "gravity": [0, 0, 0],
            "end_time_s": 0.001, "output_interval_s": 0.0005}
    base.update(kw)
    return parse_geometry_study(base)


def test_solid_deck_structure():
    study = _study()
    solid = resolve_solid_material(study.solid)
    deck = generate_solid_deck(study, _points(), solid)
    lines = deck.splitlines()
    assert "%dimension" in lines and "3" in lines
    assert "%control_sph" in lines
    assert "0, 0, 1, 0, 0, 0, 1, 1" in lines  # solid control pattern
    assert " $mat_plastic_kinematic" in lines
    assert "%particle" in lines and "point,125" in lines
    assert lines[-1] == "%end"
    # a solid is a free body: no rigid-wall cards
    assert not any(l.startswith("%rigid_wall") for l in lines)
    assert "%xsph" not in lines and "%mls" in lines


def test_elastic_deck_has_no_eos():
    study = _study(solid="elastic_steel")
    deck = generate_solid_deck(study, _points(), resolve_solid_material(study.solid))
    assert "1, 1, 1, 0" in deck.splitlines()  # %part Eosid=0
    assert "%eos" in deck.splitlines()
    assert " $eos_mie_gruneisen" not in deck


def test_johnson_cook_deck_has_mie_gruneisen():
    study = _study(solid="steel_4340")
    deck = generate_solid_deck(study, _points(), resolve_solid_material(study.solid))
    assert "1, 1, 1, 1" in deck.splitlines()  # %part Eosid=1
    assert " $mat_johnson_cook" in deck
    assert " $eos_mie_gruneisen" in deck


def test_initial_velocity_follows_particle_block():
    study = _study(initial_velocity=[0, -50, 0])
    deck = generate_solid_deck(study, _points(), resolve_solid_material(study.solid))
    lines = deck.splitlines()
    pidx = lines.index("%particle")
    vidx = lines.index("%initial_velocity")
    assert vidx > pidx  # references the body range built in %particle
    assert lines[vidx + 1] == "1, 0, -50, 0"


def test_no_velocity_card_when_unset():
    study = _study()
    deck = generate_solid_deck(study, _points(), resolve_solid_material(study.solid))
    assert "%initial_velocity" not in deck


def test_boundary_lines_appended_before_end():
    study = _study()
    bl = ["%node_set", "1", "anchor 25", "1 2 3", "%boundary_spc", "1",
          "anchor 1 1 1 0 0 0"]
    deck = generate_solid_deck(study, _points(), resolve_solid_material(study.solid), bl)
    lines = deck.splitlines()
    assert "%node_set" in lines and "%boundary_spc" in lines
    assert lines.index("%boundary_spc") < lines.index("%end")


def test_study_solid_sets_material_and_rho():
    study = _study(solid="steel_4340")
    assert study.material == "steel_4340"
    assert study.rho == 7850.0
    assert study.viscosity == 0.0
    assert study.solid == "steel_4340"


def test_study_solid_overrides_pass_through():
    study = _study(solid="steel_4340", solid_overrides={"rho": 8000.0})
    assert study.rho == 8000.0
    assert study.solid_overrides == {"rho": 8000.0}


def test_study_solid_name_in_material_rejected():
    with pytest.raises(ValueError, match="study.solid"):
        parse_geometry_study({"spacing_m": 0.004, "material": "steel_4340"})


def test_study_initial_velocity_validation():
    assert _study(initial_velocity=[1, 2, 3]).initial_velocity == (1.0, 2.0, 3.0)
    assert _study().initial_velocity is None
    with pytest.raises(ValueError, match="三元数组"):
        _study(initial_velocity=[1, 2])
    with pytest.raises(ValueError, match="有限数值"):
        _study(initial_velocity=[1, float("inf"), 0])


def test_study_unknown_solid_raises():
    with pytest.raises(Exception, match="未知固体材料"):
        _study(solid="unobtainium")