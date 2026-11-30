# -*- coding: utf-8 -*-
"""Stable object/face references derived from geometry, not OCC ordering.

A reference is readable (``object:bracket/face:7``) and carries a fingerprint
of the surface type, area, centroid and normal.  Re-running an unchanged model
keeps the same refs; after a parameter edit the fingerprint lets a caller find
the nearest matching face instead of trusting a shifted index.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.parse import quote

MAX_FACES = 200


@dataclass(frozen=True)
class FaceReference:
    ref: str
    index: int
    surface: str
    area: float
    centroid: tuple[float, float, float]
    normal: tuple[float, float, float] | None
    fingerprint: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "index": self.index,
            "surface": self.surface,
            "area": self.area,
            "centroid": list(self.centroid),
            "normal": list(self.normal) if self.normal else None,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class ObjectReference:
    ref: str
    name: str
    fingerprint: str
    face_count: int
    faces: tuple[FaceReference, ...] = ()
    faces_truncated: bool = False

    def as_dict(self, include_faces: bool = True) -> dict[str, Any]:
        payload = {
            "ref": self.ref,
            "name": self.name,
            "fingerprint": self.fingerprint,
            "face_count": self.face_count,
            "faces_truncated": self.faces_truncated,
        }
        if include_faces:
            payload["faces"] = [face.as_dict() for face in self.faces]
        return payload


def _hash(*parts: Any) -> str:
    raw = "|".join(str(part) for part in parts).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def _round(value: Any, digits: int = 4) -> float:
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return 0.0


def _vector(value: Any) -> tuple[float, float, float]:
    return (
        _round(getattr(value, "X", 0.0)),
        _round(getattr(value, "Y", 0.0)),
        _round(getattr(value, "Z", 0.0)),
    )


def _safe(callable_value: Any, default: Any = None) -> Any:
    try:
        return callable_value()
    except Exception:  # noqa: BLE001 - a broken face must not fail the report
        return default


def object_fingerprint(shape: Any) -> str:
    """Content fingerprint for an object; stable across identical reruns."""
    box = _safe(lambda: shape.bounding_box())
    size = _vector(getattr(box, "size", None)) if box is not None else (0.0,) * 3
    volume = _round(_safe(lambda: shape.volume, 0.0))
    area = _round(_safe(lambda: shape.area, 0.0))
    solids = len(_safe(lambda: shape.solids(), []) or [])
    faces = len(_safe(lambda: shape.faces(), []) or [])
    return _hash("object", size, volume, area, solids, faces)


def _face_data(shape: Any) -> list[dict[str, Any]]:
    faces = _safe(lambda: shape.faces(), []) or []
    data = []
    for face in faces:
        surface = str(_safe(lambda: face.geom_type.name, "UNKNOWN"))
        area = _round(_safe(lambda: face.area, 0.0))
        center = _vector(_safe(lambda: face.center(), None))
        normal = _safe(lambda: face.normal_at(), None)
        data.append(
            {
                "face": face,
                "surface": surface,
                "area": area,
                "centroid": center,
                "normal": _vector(normal) if normal is not None else None,
            }
        )
    data.sort(
        key=lambda item: (
            item["surface"],
            item["area"],
            item["centroid"],
        )
    )
    return data


def _face_reference(entry: dict[str, Any], object_ref: str, index: int) -> FaceReference:
    fingerprint = _hash(
        entry["surface"],
        entry["area"],
        entry["centroid"],
        entry["normal"],
    )
    return FaceReference(
        ref="{}/face:{}".format(object_ref, index),
        index=index,
        surface=entry["surface"],
        area=entry["area"],
        centroid=entry["centroid"],
        normal=entry["normal"],
        fingerprint=fingerprint,
    )


def face_references(
    shape: Any, object_ref: str = "object:shape", max_faces: int | None = MAX_FACES
) -> tuple[list[FaceReference], int, bool]:
    """Returns deterministic face refs, the total face count and truncation."""
    data = _face_data(shape)
    total = len(data)
    if max_faces is not None and max_faces >= 0:
        data = data[:max_faces]
    refs = [
        _face_reference(entry, object_ref, index + 1)
        for index, entry in enumerate(data)
    ]
    return refs, total, len(refs) < total


def _slug(name: str) -> str:
    return quote(str(name or ""), safe="") or "object"


def object_references(
    items: Iterable[dict[str, Any]], max_faces: int | None = MAX_FACES
) -> list[ObjectReference]:
    """Builds one reference per model-tree item; duplicate names get ``#n``."""
    refs: list[ObjectReference] = []
    counts: dict[str, int] = {}
    stable_ids: set[str] = set()
    for item in items:
        name = str(item.get("name") or "object")
        stable_id = str(item.get("object_id") or "").strip()
        if stable_id:
            if stable_id in stable_ids:
                raise ValueError("对象 ID 重复：{}".format(stable_id))
            stable_ids.add(stable_id)
            object_ref = "object:id:{}".format(_slug(stable_id))
        else:
            counts[name] = counts.get(name, 0) + 1
            occurrence = counts[name]
            slug = _slug(name)
            if occurrence > 1:
                slug = "{}#{}".format(slug, occurrence)
            object_ref = "object:{}".format(slug)
        shape = item.get("shape")
        faces, total, truncated = face_references(
            shape, object_ref, max_faces=max_faces
        )
        refs.append(
            ObjectReference(
                ref=object_ref,
                name=name,
                fingerprint=object_fingerprint(shape),
                face_count=total,
                faces=tuple(faces),
                faces_truncated=truncated,
            )
        )
    return refs


def shape_diagonal(shape: Any) -> float:
    box = _safe(lambda: shape.bounding_box())
    size = _vector(getattr(box, "size", None)) if box is not None else (0.0,) * 3
    return max(1e-6, (size[0] ** 2 + size[1] ** 2 + size[2] ** 2) ** 0.5)


def resolve_face(
    shape: Any,
    reference: FaceReference | dict[str, Any],
    area_tolerance: float = 0.25,
) -> dict[str, Any] | None:
    """Finds a face by fingerprint, then by index, then nearest geometry."""
    target = reference.as_dict() if isinstance(reference, FaceReference) else dict(reference)
    refs, _, _ = face_references(shape, "object:shape", max_faces=None)
    fingerprint = target.get("fingerprint")
    original_ref = str(target.get("ref") or "")
    if fingerprint:
        matches = [item for item in refs if item.fingerprint == fingerprint]
        if len(matches) == 1:
            return _resolved(shape, matches[0], "fingerprint", 0.0, original_ref)
        if len(matches) > 1:
            return None
    index = int(target.get("index") or 0)
    if 1 <= index <= len(refs):
        item = refs[index - 1]
        if not fingerprint or item.fingerprint == fingerprint:
            return _resolved(shape, item, "index", 0.0, original_ref)
    surface = str(target.get("surface") or "")
    area = _round(target.get("area", 0.0))
    centroid = tuple(target.get("centroid") or (0.0, 0.0, 0.0))
    diagonal = shape_diagonal(shape)
    best = None
    best_score = float("inf")
    ambiguous = False
    for item in refs:
        if surface and item.surface != surface:
            continue
        area_error = abs(item.area - area) / max(area, 1e-6)
        distance = (
            sum((item.centroid[i] - centroid[i]) ** 2 for i in range(3)) ** 0.5
        ) / diagonal
        score = area_error + distance
        if score < best_score - 1e-6:
            best, best_score, ambiguous = item, score, False
        elif abs(score - best_score) <= 1e-6:
            ambiguous = True
    if best is not None and not ambiguous and best_score <= area_tolerance:
        return _resolved(
            shape, best, "nearest", round(best_score, 4), original_ref
        )
    return None


def _resolved(
    shape: Any,
    reference: FaceReference,
    method: str,
    score: float,
    ref: str = "",
) -> dict[str, Any]:
    data = _face_data(shape)
    face = None
    if 1 <= reference.index <= len(data):
        face = data[reference.index - 1]["face"]
    payload = reference.as_dict()
    if ref:
        payload["ref"] = ref
    return {
        "face": face,
        "reference": payload,
        "method": method,
        "score": score,
    }


__all__ = [
    "FaceReference",
    "MAX_FACES",
    "ObjectReference",
    "face_references",
    "object_fingerprint",
    "object_references",
    "resolve_face",
    "shape_diagonal",
]