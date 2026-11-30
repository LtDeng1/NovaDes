# -*- coding: utf-8 -*-
"""Even-odd scanline hatching for section rings (no PDF clip needed)."""
from __future__ import annotations

import math


def hatch_segments(
    rings,
    spacing: float = 3.0,
    angle: float = 45.0,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    if spacing <= 0:
        return []
    radians = math.radians(angle)
    cosine, sine = math.cos(radians), math.sin(radians)
    edges: list[tuple[float, float, float, float]] = []
    low = math.inf
    high = -math.inf
    for ring in rings:
        if len(ring) < 3:
            continue
        transformed = [
            (x * cosine + y * sine, -x * sine + y * cosine) for x, y in ring
        ]
        for index, start in enumerate(transformed):
            end = transformed[(index + 1) % len(transformed)]
            if abs(start[1] - end[1]) <= 1e-9:
                continue
            edges.append((start[0], start[1], end[0], end[1]))
            low = min(low, start[1], end[1])
            high = max(high, start[1], end[1])
    if not edges:
        return []
    first = math.ceil(low / spacing) * spacing
    lines: list[tuple[tuple[float, float], tuple[float, float]]] = []
    value = first
    while value <= high + 1e-9:
        hits: list[float] = []
        for u1, v1, u2, v2 in edges:
            if (v1 <= value < v2) or (v2 <= value < v1):
                hits.append(u1 + (value - v1) * (u2 - u1) / (v2 - v1))
        hits.sort()
        for index in range(0, len(hits) - 1, 2):
            if hits[index + 1] - hits[index] <= 1e-7:
                continue
            lines.append(
                (
                    (
                        hits[index] * cosine - value * sine,
                        hits[index] * sine + value * cosine,
                    ),
                    (
                        hits[index + 1] * cosine - value * sine,
                        hits[index + 1] * sine + value * cosine,
                    ),
                )
            )
        value += spacing
    return lines


__all__ = ["hatch_segments"]