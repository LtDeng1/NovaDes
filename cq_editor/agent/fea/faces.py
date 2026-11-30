# -*- coding: utf-8 -*-
"""Stable face references for the mesher, loads, supports and checks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from ..references import object_references, resolve_face


@dataclass(frozen=True)
class FaceTarget:
    id: int
    ref: str
    short_ref: str
    object_ref: str
    object_name: str
    surface: str
    area: float
    center: tuple[float, float, float]
    normal: tuple[float, float, float] | None
    face: Any


def _area_center(face: Any) -> tuple[float, tuple[float, float, float]]:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face.wrapped, props)
    center = props.CentreOfMass()
    return float(props.Mass()), (center.X(), center.Y(), center.Z())


def _normal(face: Any) -> tuple[float, float, float] | None:
    try:
        point = face.normal_at()
    except Exception:  # noqa: BLE001 - a curved face may have no single normal
        return None
    return (float(point.X), float(point.Y), float(point.Z))


class FaceTable:
    """Every face of every selected object, with the document's stable refs."""

    def __init__(self, items: Iterable[dict[str, Any]]):
        self.items = list(items)
        self.by_ref: dict[str, FaceTarget] = {}
        self.by_id: dict[int, FaceTarget] = {}
        self.objects: list[dict[str, Any]] = []
        references = object_references(self.items, max_faces=None)
        next_id = 0
        for item, reference in zip(self.items, references):
            shape = item.get("shape")
            name = str(item.get("name") or "object")
            object_ref = reference.ref
            short_object = object_ref.split(":", 1)[-1]
            self.objects.append(
                {
                    "ref": object_ref,
                    "short": short_object,
                    "name": name,
                }
            )
            for face_ref in reference.faces:
                resolved = resolve_face(shape, face_ref)
                if not resolved or resolved.get("face") is None:
                    raise ValueError(
                        "无法解析面引用：{}".format(face_ref.ref)
                    )
                face = resolved["face"]
                area, center = _area_center(face)
                short_ref = "{}/face:{}".format(short_object, face_ref.index)
                target = FaceTarget(
                    id=next_id,
                    ref=face_ref.ref,
                    short_ref=short_ref,
                    object_ref=object_ref,
                    object_name=name,
                    surface=face_ref.surface,
                    area=area,
                    center=center,
                    normal=_normal(face),
                    face=face,
                )
                self.by_ref[target.ref] = target
                self.by_ref[target.short_ref] = target
                self.by_id[target.id] = target
                next_id += 1
        self._bare = len(self.objects) == 1

    def resolve(self, reference: str, where: str = "face") -> FaceTarget:
        text = str(reference or "").strip()
        if text in self.by_ref:
            return self.by_ref[text]
        if text.startswith("object:") and text[7:] in self.by_ref:
            return self.by_ref[text[7:]]
        if text.startswith("face:") and self._bare:
            for target in self.by_id.values():
                if target.ref.endswith("/" + text):
                    return target
        raise ValueError(
            "{} 未找到面引用：{}；请先用 list_references 查看可用面".format(
                where, text or "(空)"
            )
        )

    def resolve_many(
        self, references: Iterable[str], where: str
    ) -> tuple[FaceTarget, ...]:
        return tuple(
            self.resolve(reference, "{}[{}]".format(where, index))
            for index, reference in enumerate(references)
        )

    def resolve_object(self, value: str, where: str = "part") -> dict[str, Any]:
        text = str(value or "").strip()
        exact = [
            item
            for item in self.objects
            if text in (item["ref"], item["short"], item["name"])
        ]
        if len(exact) == 1:
            return exact[0]
        if len(exact) > 1:
            raise ValueError(
                "{} 名称匹配到多个零件：{}；请使用完整引用".format(where, text)
            )
        raise ValueError(
            "{} 未找到零件：{}；可用零件：{}".format(
                where,
                text or "(空)",
                ", ".join(item["ref"] for item in self.objects),
            )
        )


__all__ = ["FaceTable", "FaceTarget"]