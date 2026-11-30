# -*- coding: utf-8 -*-
"""Study schema for the CAD-geometry SPH case (P2, 3D BRep fill).

The fluid volume is a real model solid; the study carries the particle
spacing, material (Tait-fluid library), gravity, termination and the wall
mapping (fluid auto walls, an optional container, curved-face faceting).
Units are SI (metres, kg/m^3, m/s^2); model millimetres are converted by
``unit_scale``.  The solver caps rigid walls at 8 (MaxRigidWalls), so curved
faces are approximated by a bounded number of planar facets.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .materials import DEFAULT_C0, DEFAULT_GAMMA, resolve_material
from .solid_materials import is_solid_material, resolve_solid_material

MAX_RIGID_WALLS = 8  # solver hard limit (Variables.f90 MaxRigidWalls)


def _positive(value: Any, where: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("{} 必须是数值".format(where)) from exc
    if not math.isfinite(number) or number <= 0:
        raise ValueError("{} 必须是正的有限数值".format(where))
    return number


def _nonnegative(value: Any, where: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("{} 必须是数值".format(where)) from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError("{} 必须是非负的有限数值".format(where))
    return number


@dataclass(frozen=True)
class GeometryStudy:
    spacing_m: float
    part: str = ""
    dimension: int = 3
    material: str = "water"
    rho: float = 1000.0
    viscosity: float = 0.001
    sound_speed_m: float = DEFAULT_C0
    tait_gamma: float = DEFAULT_GAMMA
    gravity: tuple[float, float, float] = (0.0, -9.81, 0.0)
    end_time_s: float = 0.3
    output_interval_s: float = 0.006
    energy_interval_steps: int = 20
    dt_scale: float = 0.2
    checkpoint_interval: int = 500
    shrink: float = 0.5
    unit_scale: float = 1e-3
    walls: Any = "auto"
    wall_padding: float = 0.5
    container: str = ""
    container_faces: Any = None
    wall_facets: int = MAX_RIGID_WALLS
    stl: str = ""
    node_sets: Any = None
    solid: str = ""
    solid_overrides: Any = None
    initial_velocity: tuple | None = None
    checks: list = field(default_factory=list)


_ALLOWED = {
    "spacing_m", "part", "dimension", "material", "rho", "viscosity",
    "sound_speed_m", "tait_gamma", "gravity", "end_time_s", "output_interval_s",
    "energy_interval_steps", "dt_scale", "checkpoint_interval", "shrink",
    "unit_scale", "walls",
    "wall_padding", "container", "container_faces", "wall_facets", "checks",
    "stl", "node_sets", "solid", "solid_overrides", "initial_velocity",
}


def _gravity(raw: Any) -> tuple[float, float, float]:
    if raw is None:
        return (0.0, -9.81, 0.0)
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise ValueError("gravity 必须是三元数组 [gx, gy, gz]")
    values = tuple(float(component) for component in raw)
    if not all(math.isfinite(component) for component in values):
        raise ValueError("gravity 分量必须是有限数值")
    return values


def _velocity(raw: Any) -> tuple | None:
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise ValueError("initial_velocity 必须是三元数组 [vx, vy, vz]")
    values = tuple(float(component) for component in raw)
    if not all(math.isfinite(component) for component in values):
        raise ValueError("initial_velocity 分量必须是有限数值")
    return values


def parse_geometry_study(raw: Any) -> GeometryStudy:
    """Validates the geometry study; every error names the field."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("study 必须是对象")
    unknown = set(raw) - _ALLOWED
    if unknown:
        raise ValueError(
            "study 包含未知字段：{}".format(", ".join(sorted(unknown)))
        )
    if "spacing_m" not in raw:
        raise ValueError("geometry study 必须提供 spacing_m")
    spacing = _positive(raw["spacing_m"], "spacing_m")
    dimension = int(raw.get("dimension", 3))
    if dimension != 3:
        raise ValueError("几何算例当前仅支持 dimension=3；2D 请用 case=dam")
    shrink = float(raw.get("shrink", 0.5))
    if not 0.0 <= shrink < 1.0:
        raise ValueError("shrink 必须在 [0, 1) 范围内")
    end_time = _positive(raw.get("end_time_s", 0.3), "end_time_s")
    interval = _positive(raw.get("output_interval_s", 0.006), "output_interval_s")
    if interval > end_time:
        raise ValueError("output_interval_s 不能大于 end_time_s")
    walls = raw.get("walls", "auto")
    if walls not in ("auto", "none") and not isinstance(walls, list):
        raise ValueError('walls 必须是 "auto"、"none" 或面引用数组')
    solid_name = str(raw.get("solid") or "").strip()
    solid_overrides = raw.get("solid_overrides")
    if solid_name:
        solid_resolved = resolve_solid_material(solid_name, solid_overrides)
        material_name = solid_resolved["name"]
        rho_value = solid_resolved["rho"]
        viscosity_value = 0.0
    else:
        if is_solid_material(raw.get("material")):
            raise ValueError("固体材料请用 study.solid 指定剖面（而非 material）")
        resolved = resolve_material(
            raw.get("material", "water"), raw.get("rho"), raw.get("viscosity")
        )
        material_name = resolved["name"]
        rho_value = resolved["rho"]
        viscosity_value = resolved["viscosity"]
    gamma = float(raw.get("tait_gamma", DEFAULT_GAMMA))
    if not math.isfinite(gamma) or gamma <= 1.0:
        raise ValueError("tait_gamma 必须是大于 1 的有限数值")
    facets = int(raw.get("wall_facets", MAX_RIGID_WALLS))
    if not 1 <= facets <= MAX_RIGID_WALLS:
        raise ValueError(
            "wall_facets 必须在 1..{}（求解器刚性壁面上限）".format(MAX_RIGID_WALLS)
        )
    container_faces = raw.get("container_faces")
    if container_faces is not None and not isinstance(container_faces, list):
        raise ValueError("container_faces 必须是面引用数组")
    stl = str(raw.get("stl") or "").strip()
    node_sets = raw.get("node_sets")
    if node_sets is not None and not isinstance(node_sets, list):
        raise ValueError("node_sets 必须是数组")
    return GeometryStudy(
        spacing_m=spacing,
        part=str(raw.get("part") or ""),
        dimension=dimension,
        material=material_name,
        rho=_positive(rho_value, "rho"),
        viscosity=_nonnegative(viscosity_value, "viscosity"),
        sound_speed_m=_positive(raw.get("sound_speed_m", DEFAULT_C0), "sound_speed_m"),
        tait_gamma=gamma,
        gravity=_gravity(raw.get("gravity")),
        end_time_s=end_time,
        output_interval_s=interval,
        energy_interval_steps=max(1, int(raw.get("energy_interval_steps", 20))),
        dt_scale=_positive(raw.get("dt_scale", 0.2), "dt_scale"),
        checkpoint_interval=max(1, int(raw.get("checkpoint_interval", 500))),
        shrink=shrink,
        unit_scale=_positive(raw.get("unit_scale", 1e-3), "unit_scale"),
        walls=walls,
        wall_padding=_positive(raw.get("wall_padding", 0.5), "wall_padding"),
        container=str(raw.get("container") or ""),
        container_faces=container_faces,
        wall_facets=facets,
        stl=stl,
        node_sets=node_sets,
        solid=solid_name,
        solid_overrides=solid_overrides,
        initial_velocity=_velocity(raw.get("initial_velocity")),
        checks=list(raw.get("checks") or []),
    )


__all__ = ["MAX_RIGID_WALLS", "GeometryStudy", "parse_geometry_study"]