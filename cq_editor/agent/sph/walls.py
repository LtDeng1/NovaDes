# -*- coding: utf-8 -*-
"""Map CAD faces to solver ``%rigid_wall`` planes.

A rigid wall is a plane (point + inward normal) with optional tangential
half-extents; extent 0 lets the solver size the wall to the fluid bounding
box (FluidWallState.WithinWallExtent), which avoids having to match the
solver's internal tangent axes.  The dam example confirms the normal points
INTO the fluid, so a fluid solid's outward face normal is flipped.

P2 auto-mapping covers planar faces only; a curved face has no single
normal and is skipped (reported, not silently dropped).
"""
from __future__ import annotations

from typing import Any

from .common import SphError


def _fmt(values: tuple[float, ...]) -> str:
    return ", ".join("{:.10g}".format(float(value)) for value in values)


def _card(point, normal, part_id: int, friction: float = 0.0) -> list[str]:
    return [
        "%rigid_wall",
        "1, {}, 0.0, {}, {}".format(
            part_id, _fmt(point), _fmt(normal)
        ) + (", {:.10g}".format(friction) if friction else ""),
        "%rigid_wall_extent",
        "0",
    ]


def _inward(normal: tuple[float, float, float]) -> tuple[float, float, float]:
    return (-normal[0], -normal[1], -normal[2])


def _is_planar(target: Any) -> bool:
    return target.normal is not None and str(target.surface).upper() == "PLANE"


def wall_cards(
    face_table: Any,
    walls: Any,
    part_id: int = 1,
) -> tuple[list[str], dict[str, Any]]:
    """Returns (deck card lines, info) for the requested wall mapping."""
    cards: list[str] = []
    used: list[str] = []
    skipped: list[str] = []
    if walls == "auto":
        targets = list(face_table.by_id.values())
        for target in targets:
            if not _is_planar(target):
                skipped.append(target.short_ref)
                continue
            cards.extend(_card(target.center, _inward(target.normal), part_id))
            used.append(target.short_ref)
    elif isinstance(walls, list):
        for index, entry in enumerate(walls):
            if isinstance(entry, dict):
                ref = str(entry.get("face") or "")
                flip = bool(entry.get("flip", True))
                friction = float(entry.get("friction", 0.0))
            else:
                ref, flip, friction = str(entry), True, 0.0
            target = face_table.resolve(ref, "walls[{}]".format(index))
            if not _is_planar(target):
                raise SphError(
                    "壁面引用 {} 非平面（{}），没有单一法向；请用平面".format(
                        target.short_ref, target.surface
                    )
                )
            normal = _inward(target.normal) if flip else target.normal
            cards.extend(_card(target.center, normal, part_id, friction))
            used.append(target.short_ref)
    else:
        raise SphError('walls 必须是 "auto" 或面引用数组')
    info = {
        "wall_count": len(used),
        "walls": used,
        "skipped_curved": skipped,
    }
    return cards, info


__all__ = ["wall_cards"]