# -*- coding: utf-8 -*-
"""Tait-fluid material library: presets, overrides and card emission."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.materials import (
    material_cards,
    preset_names,
    resolve_material,
)


def test_water_preset_defaults():
    resolved = resolve_material("water", None, None)
    assert resolved["rho"] == 1000.0
    assert resolved["viscosity"] == 0.001


def test_oil_preset_and_override():
    resolved = resolve_material("oil", None, None)
    assert resolved["rho"] == 900.0 and resolved["viscosity"] == 0.05
    overridden = resolve_material("oil", 850.0, 0.02)
    assert overridden["rho"] == 850.0 and overridden["viscosity"] == 0.02


def test_unknown_material_lists_options():
    with pytest.raises(SphError, match="未知材料"):
        resolve_material("unobtainium", None, None)
    assert "water" in preset_names() and "oil" in preset_names()


def test_material_cards_emit_water_and_tait():
    resolved = resolve_material("water", None, None)
    cards = material_cards(resolved, gamma=7.0, c0=40.0)
    assert any("$mat_water" in c for c in cards)
    assert any("$eos_tait" in c for c in cards)
    assert "1, 1000, 0.001" in cards
    assert "1, 7, 40" in cards


def test_custom_sound_speed_and_gamma():
    resolved = resolve_material("water", None, None)
    cards = material_cards(resolved, gamma=6.0, c0=120.0)
    assert "1, 6, 120" in cards


def test_invalid_gamma_and_c0_raise():
    resolved = resolve_material("water", None, None)
    with pytest.raises(SphError, match="tait_gamma"):
        material_cards(resolved, gamma=1.0, c0=40.0)
    with pytest.raises(SphError, match="sound_speed_m"):
        material_cards(resolved, gamma=7.0, c0=0.0)