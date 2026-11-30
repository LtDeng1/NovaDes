# -*- coding: utf-8 -*-
"""Curated SPH material library (P2): weakly-compressible Tait fluids.

The solver supports many material/EOS families (DataIn_MaterialEos.f90).
This library covers Newtonian fluids via ``$mat_water`` + ``$eos_tait`` --
the combination verified by the dam example -- with named density/viscosity
presets and overridable sound speed / Tait gamma.  Solid strength models
(Johnson-Cook, plastic_kinematic) live in :mod:`solid_materials` and use the
solid control profile (:mod:`deck_solid`), selected by ``study.solid``.
"""
from __future__ import annotations

from typing import Any

from .common import SphError

# Named fluid presets: (density kg/m^3, dynamic viscosity Pa.s).
FLUID_PRESETS: dict[str, dict[str, float]] = {
    "water": {"rho": 1000.0, "viscosity": 0.001},
    "seawater": {"rho": 1025.0, "viscosity": 0.001},
    "oil": {"rho": 900.0, "viscosity": 0.05},
    "glycerin": {"rho": 1260.0, "viscosity": 1.5},
}

# Tait defaults match the verified dam example.  c0 is the weakly-
# compressible artificial sound speed (not the physical 1480 m/s); pick
# ~10x the expected peak flow speed for a given case.
DEFAULT_GAMMA = 7.0
DEFAULT_C0 = 40.0


def preset_names() -> list[str]:
    return sorted(FLUID_PRESETS)


def resolve_material(
    material: str, rho: Any, viscosity: Any
) -> dict[str, float]:
    """Preset defaults with explicit study overrides; errors name the field."""
    name = str(material or "water").strip().lower()
    if name not in FLUID_PRESETS:
        raise SphError(
            "未知材料：{}；可用：{}".format(name, ", ".join(preset_names()))
        )
    preset = FLUID_PRESETS[name]
    return {
        "name": name,
        "rho": float(rho) if rho is not None else preset["rho"],
        "viscosity": float(viscosity) if viscosity is not None else preset["viscosity"],
    }


def material_cards(
    resolved: dict[str, float], gamma: float, c0: float, mid: int = 1, eid: int = 1
) -> list[str]:
    """Emits the %material and %eos blocks for a Tait fluid."""
    if gamma <= 1.0:
        raise SphError("tait_gamma 必须大于 1")
    if c0 <= 0.0:
        raise SphError("sound_speed_m 必须为正")
    return [
        "%material", "1", " $mat_water",
        "{}, {:.10g}, {:.10g}".format(mid, resolved["rho"], resolved["viscosity"]),
        "%eos", "1", " $eos_tait",
        "{}, {:.10g}, {:.10g}".format(eid, gamma, c0),
    ]


__all__ = [
    "DEFAULT_C0",
    "DEFAULT_GAMMA",
    "FLUID_PRESETS",
    "material_cards",
    "preset_names",
    "resolve_material",
]