# -*- coding: utf-8 -*-
"""Classify a hole as through, blind, or unknown from its two local ends.

The old rule compared the cylindrical wall length with the whole shape's
bounding-box span along the hole axis, so a distant boss made a through hole
look blind.  This module probes only the material immediately outside each
opening: an open end sees air, a blind bottom sees material.  When the kernel
cannot classify an end, or the two probes disagree (a cone bottom, a very thin
skin), the answer is ``None`` (未确定) rather than a guess.
"""
from __future__ import annotations

import math
from typing import Any

_PROBE_TOLERANCE = 1e-6


def _offset(point, direction, distance):
    return (
        point[0] + direction[0] * distance,
        point[1] + direction[1] * distance,
        point[2] + direction[2] * distance,
    )


def _inside(shape: Any, point, tolerance: float) -> bool | None:
    method = getattr(shape, "is_inside", None)
    if not callable(method):
        return None
    try:
        return bool(method(point, tolerance))
    except Exception:  # noqa: BLE001 - an unclassifiable point is unknown
        return None


def _blocked(shape: Any, point, outward, epsilon: float) -> bool | None:
    """True when material sits just outside this opening."""
    near = _inside(shape, _offset(point, outward, epsilon), _PROBE_TOLERANCE)
    far = _inside(shape, _offset(point, outward, epsilon * 4.0), _PROBE_TOLERANCE)
    if near is None or far is None or near != far:
        return None
    return near


def classify_through(
    shape: Any,
    origin,
    direction,
    span_start: float,
    span_end: float,
) -> bool | None:
    """Returns True (through), False (blind), or None (未确定)."""
    length = abs(float(span_end) - float(span_start))
    if not math.isfinite(length) or length <= 1e-6:
        return None
    epsilon = max(1e-5, min(0.01, length * 1e-3))
    start = _offset(origin, direction, float(span_start))
    end = _offset(origin, direction, float(span_end))
    backward = tuple(-value for value in direction)
    start_blocked = _blocked(shape, start, backward, epsilon)
    if start_blocked is None:
        return None
    end_blocked = _blocked(shape, end, direction, epsilon)
    if end_blocked is None:
        return None
    if not start_blocked and not end_blocked:
        return True
    if start_blocked != end_blocked:
        return False
    # Material beyond both ends means an internal cavity, not a normal hole.
    return None


__all__ = ["classify_through"]