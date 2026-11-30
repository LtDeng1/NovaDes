# -*- coding: utf-8 -*-
"""Curated solid strength-model presets (P2 remainder): metal plasticity.

The solver's solid constitutive models (StrengthModel.f90) are selected by
``$mat_*`` and need a solid control profile (deck_solid).  This library covers
the two metal families verified against the src2 examples:

* ``$mat_johnson_cook`` (MatType 6, SeMat4_): 16 cMat =
  G, A, B, n, C, m, Tm, Tr, eps0, Cp, damage_flag, D1, D2, D3, D4, D5,
  paired with ``$eos_mie_gruneisen`` (cEos = c0, S1, S2, S3, gamma0, a).
* ``$mat_plastic_kinematic`` (MatType 5, SeMat3_): 8 cMat =
  E, nu, sigma_y, Et, beta, 0, 0, 0; no EOS (elastic mean stress from E/nu).

Preset numbers are typical literature values (NOT certified); every field is
overridable.  Johnson-Cook damage (D1..D5) is off by default (damage_flag=0).
"""
from __future__ import annotations

from typing import Any

from .common import SphError

# model -> (cMat length, eos length or None)
_MODEL_SHAPE = {"johnson_cook": (16, 6), "plastic_kinematic": (8, None)}

SOLID_PRESETS: dict[str, dict[str, Any]] = {
    "steel_4340": {
        "model": "johnson_cook", "rho": 7850.0,
        "cMat": [77e9, 792e6, 510e6, 0.26, 0.014, 1.03, 1793.0, 293.0,
                 1.0, 477.0, 0, 0, 0, 0, 0, 0],
        "eos": [4569.0, 1.49, 0, 0, 2.17, 0.46],
    },
    "aluminum_6061": {
        "model": "johnson_cook", "rho": 2700.0,
        "cMat": [26e9, 324e6, 114e6, 0.42, 0.002, 1.34, 855.0, 293.0,
                 1.0, 896.0, 0, 0, 0, 0, 0, 0],
        "eos": [5328.0, 1.338, 0, 0, 2.0, 0.46],
    },
    "elastic_steel": {
        "model": "plastic_kinematic", "rho": 7850.0,
        "cMat": [200e9, 0.3, 1e30, 0, 0, 0, 0, 0], "eos": None,
    },
    "elastic_aluminum": {
        "model": "plastic_kinematic", "rho": 2700.0,
        "cMat": [69e9, 0.33, 1e30, 0, 0, 0, 0, 0], "eos": None,
    },
}


def solid_preset_names() -> list[str]:
    return sorted(SOLID_PRESETS)


def is_solid_material(name: Any) -> bool:
    return str(name or "").strip().lower() in SOLID_PRESETS


def _numbers(raw: Any, count: int, where: str) -> list[float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != count:
        raise SphError("{} 必须是 {} 元数组".format(where, count))
    out = []
    for value in raw:
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            raise SphError("{} 分量必须是有限数值".format(where))
        out.append(number)
    return out


def resolve_solid_material(name: str, overrides: Any = None) -> dict[str, Any]:
    """Preset defaults with explicit overrides (rho / cMat / eos)."""
    key = str(name or "").strip().lower()
    if key not in SOLID_PRESETS:
        raise SphError(
            "未知固体材料：{}；可用：{}".format(key, ", ".join(solid_preset_names()))
        )
    preset = SOLID_PRESETS[key]
    model = preset["model"]
    ncmat, neos = _MODEL_SHAPE[model]
    overrides = overrides or {}
    if not isinstance(overrides, dict):
        raise SphError("solid_overrides 必须是对象")
    rho = float(overrides.get("rho", preset["rho"]))
    if rho <= 0:
        raise SphError("固体 rho 必须为正")
    cmat = _numbers(overrides.get("cMat", preset["cMat"]), ncmat, "solid cMat")
    eos = preset["eos"]
    if "eos" in overrides:
        if neos is None:
            raise SphError("{} 不需要 EOS".format(model))
        eos = _numbers(overrides["eos"], neos, "solid eos")
    return {"name": key, "model": model, "rho": rho, "cMat": cmat, "eos": eos}


def _fmt(values: list[float]) -> str:
    return ", ".join("{:.10g}".format(value) for value in values)


def solid_material_cards(
    resolved: dict[str, Any], mid: int = 1, eid: int = 1
) -> list[str]:
    """Emits %material (+ %eos) blocks for a solid strength model."""
    model = resolved["model"]
    cmat = resolved["cMat"]
    lines = ["%material", "1", " $mat_{}".format(model)]
    head = [mid, resolved["rho"]] + cmat[:8]
    lines.append(_fmt(head))
    if len(cmat) > 8:
        lines.append(_fmt(cmat[8:]))
    if resolved["eos"] is None:
        lines += ["%eos", "0"]
    else:
        lines += ["%eos", "1", " $eos_mie_gruneisen",
                  _fmt([eid] + resolved["eos"])]
    return lines


__all__ = [
    "SOLID_PRESETS",
    "is_solid_material",
    "resolve_solid_material",
    "solid_material_cards",
    "solid_preset_names",
]