# -*- coding: utf-8 -*-
"""Section-plane cutting and planar section-ring extraction."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

from .project import VIEW_AXIS, project_point
from .types import DrawingError

_AXIS_INDEX = {"front": 1, "top": 2, "right": 0}


@dataclass(frozen=True)
class SectionSpec:
    view: str
    offset: float = 0.0
    label: str = ""
    hatch_spacing: float = 3.0


@dataclass
class SectionCut:
    spec: SectionSpec
    shapes: list[Any]
    rings: list[list[tuple[float, float]]]


def parse_sections(raw: Any) -> list[SectionSpec]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise DrawingError("sections 必须是数组")
    specs: list[SectionSpec] = []
    seen_views: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise DrawingError("sections[{}] 必须是对象".format(index))
        view = str(item.get("view") or "front").strip().lower()
        if view not in _AXIS_INDEX:
            raise DrawingError("剖视只支持 front/top/right：{}".format(view))
        if view in seen_views:
            raise DrawingError("每个视图最多一个剖视：{}".format(view))
        seen_views.add(view)
        try:
            offset = float(item.get("offset", 0.0))
            spacing = float(item.get("hatch_spacing", 3.0))
        except (TypeError, ValueError) as exc:
            raise DrawingError("剖视 offset/hatch_spacing 必须是数字") from exc
        if not math.isfinite(offset) or not math.isfinite(spacing):
            raise DrawingError("剖视 offset/hatch_spacing 必须是有限数字")
        if spacing < 0.5:
            raise DrawingError("剖视 hatch_spacing 至少为 0.5")
        label = str(item.get("label") or "").replace("\n", " ").strip()
        letter = chr(ord("A") + index % 26)
        if not label:
            label = "{}-{}".format(letter, letter)
        specs.append(SectionSpec(view=view, offset=offset, label=label,
                                 hatch_spacing=spacing))
    return specs


def section_for_view(specs: Iterable[SectionSpec], view: str) -> SectionSpec | None:
    for spec in specs:
        if spec.view == view:
            return spec
    return None


def _shape_side(shape: Any, spec: SectionSpec) -> str:
    """Returns cut / keep / remove for one body relative to the section plane."""
    box = shape.bounding_box()
    index = _AXIS_INDEX[spec.view]
    low = (box.min.X, box.min.Y, box.min.Z)[index]
    high = (box.max.X, box.max.Y, box.max.Z)[index]
    if spec.view == "front":
        if high <= spec.offset:
            return "remove"
        if low >= spec.offset:
            return "keep"
        return "cut"
    if low >= spec.offset:
        return "remove"
    if high <= spec.offset:
        return "keep"
    return "cut"


def _cut_box(shape: Any, spec: SectionSpec):
    from build123d import Align, Box, Pos

    box = shape.bounding_box()
    size = max(
        box.max.X - box.min.X,
        box.max.Y - box.min.Y,
        box.max.Z - box.min.Z,
    )
    margin = size * 0.1 + 5.0
    index = _AXIS_INDEX[spec.view]
    low = (box.min.X, box.min.Y, box.min.Z)[index]
    high = (box.max.X, box.max.Y, box.max.Z)[index]
    if not (low + 1e-6 < spec.offset < high - 1e-6):
        raise DrawingError(
            "剖切偏移必须在模型 {} 方向范围内：{:.2f}".format(spec.view, spec.offset)
        )
    x_min, y_min, z_min = box.min.X - margin, box.min.Y - margin, box.min.Z - margin
    x_span = box.max.X - box.min.X + 2 * margin
    y_span = box.max.Y - box.min.Y + 2 * margin
    z_span = box.max.Z - box.min.Z + 2 * margin
    if spec.view == "front":
        # The front camera looks along +Y; remove the half in front of the plane.
        depth = spec.offset - y_min
        return Pos(x_min, y_min, z_min) * Box(
            x_span, depth, z_span, align=(Align.MIN, Align.MIN, Align.MIN)
        )
    if spec.view == "top":
        # The top camera looks along -Z; remove the upper half.
        depth = (box.max.Z + margin) - spec.offset
        return Pos(x_min, y_min, spec.offset) * Box(
            x_span, y_span, depth, align=(Align.MIN, Align.MIN, Align.MIN)
        )
    # The right camera looks along -X; remove the near half.
    depth = (box.max.X + margin) - spec.offset
    return Pos(spec.offset, y_min, z_min) * Box(
        depth, y_span, z_span, align=(Align.MIN, Align.MIN, Align.MIN)
    )


def _point(value) -> tuple[float, float, float]:
    return (
        float(getattr(value, "X", 0.0)),
        float(getattr(value, "Y", 0.0)),
        float(getattr(value, "Z", 0.0)),
    )


def _edge_samples(edge: Any) -> list[tuple[float, float, float]]:
    try:
        kind = edge.geom_type.name
    except Exception:  # noqa: BLE001
        kind = ""
    if kind == "LINE":
        count = 2
    else:
        try:
            count = max(8, min(48, int(float(edge.length) / 1.0)))
        except Exception:  # noqa: BLE001
            count = 12
    samples: list[tuple[float, float, float]] = []
    for index in range(count + 1):
        try:
            point = _point(edge.position_at(index / count))
        except Exception:  # noqa: BLE001
            continue
        if not samples or samples[-1] != point:
            samples.append(point)
    return samples


def _same_point(first, second) -> bool:
    return all(abs(a - b) <= 1e-6 for a, b in zip(first, second))


def _wire_chain(edge_samples: list[list[tuple[float, float, float]]]):
    remaining = [list(samples) for samples in edge_samples if len(samples) >= 2]
    if not remaining:
        return []
    chain = remaining.pop(0)
    while remaining:
        tail = chain[-1]
        best = None
        for index, samples in enumerate(remaining):
            if _same_point(samples[0], tail):
                best = (index, samples)
                break
            if _same_point(samples[-1], tail):
                best = (index, list(reversed(samples)))
                break
        if best is None:
            break
        index, samples = best
        chain.extend(samples[1:])
        remaining.pop(index)
    if len(chain) > 2 and _same_point(chain[0], chain[-1]):
        chain.pop()
    return chain


def _face_rings(face: Any, view: str) -> list[list[tuple[float, float]]]:
    rings: list[list[tuple[float, float]]] = []
    try:
        wires = [face.outer_wire(), *list(face.inner_wires())]
    except Exception:  # noqa: BLE001
        return rings
    for wire in wires:
        try:
            edges = list(wire.edges())
        except Exception:  # noqa: BLE001
            continue
        chain = _wire_chain([_edge_samples(edge) for edge in edges])
        if len(chain) < 3:
            continue
        rings.append([project_point(view, point) for point in chain])
    return rings


def _on_section(face: Any, view: str, offset: float) -> bool:
    try:
        center = face.center()
        normal = face.normal_at(center)
    except Exception:  # noqa: BLE001
        return False
    axis = VIEW_AXIS[view]
    if abs(sum(axis[i] * _point(normal)[i] for i in range(3))) < 0.98:
        return False
    coordinate = _point(center)[_AXIS_INDEX[view]]
    return abs(coordinate - offset) <= 0.08


def build_section_cut(shapes: Iterable[Any], spec: SectionSpec) -> SectionCut:
    cut_shapes: list[Any] = []
    rings: list[list[tuple[float, float]]] = []
    for shape in shapes:
        side = _shape_side(shape, spec)
        if side == "remove":
            continue
        if side == "keep":
            cut_shapes.append(shape)
            continue
        try:
            cut = shape.cut(_cut_box(shape, spec))
        except DrawingError:
            raise
        except Exception as exc:  # noqa: BLE001 - explicit user-facing error
            raise DrawingError("剖视切割失败：{}".format(exc)) from exc
        if cut is None:
            continue
        try:
            if float(cut.volume) <= 1e-9:
                continue
        except Exception:  # noqa: BLE001
            pass
        cut_shapes.append(cut)
        try:
            faces = list(cut.faces())
        except Exception:  # noqa: BLE001
            continue
        for face in faces:
            if _on_section(face, spec.view, spec.offset):
                rings.extend(_face_rings(face, spec.view))
    return SectionCut(spec=spec, shapes=cut_shapes, rings=rings)


__all__ = [
    "SectionCut",
    "SectionSpec",
    "build_section_cut",
    "parse_sections",
    "section_for_view",
]