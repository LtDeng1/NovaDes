# -*- coding: utf-8 -*-
"""Meshing and material assignment for one part or a bonded assembly."""
from __future__ import annotations

from typing import Any, Iterable

import numpy as np

from .assembly_mesh import combine
from .faces import FaceTable, FaceTarget
from .materials import Material
from .netgen_mesh import VolumeMesh, mesh_part
from .study import Study


def material_for(study: Study, obj: dict[str, Any]) -> Material:
    keys = [obj["ref"], obj["short"], obj["name"]]
    found = [
        study.part_materials[key]
        for key in keys
        if key in study.part_materials
    ]
    if len(found) > 1:
        raise ValueError("零件 {} 的 material 指定了多次".format(obj["ref"]))
    material = found[0] if found else study.material
    if material is None:
        raise ValueError(
            "零件 {} 没有材料：请在 study.material 或 study.parts 中给出 E、nu、"
            "yield，或使用材料库 id".format(obj["ref"])
        )
    return material


def default_size(shape: Any) -> float:
    return max(float(shape.bounding_box().diagonal) / 40.0, 1e-3)


def mesh_study(
    items: Iterable[dict[str, Any]],
    study: Study,
    faces: FaceTable,
    timeout: float,
) -> tuple[VolumeMesh, list[Material]]:
    by_object: dict[str, list[FaceTarget]] = {}
    for target in faces.by_id.values():
        by_object.setdefault(target.object_ref, []).append(target)
    items = list(items)
    materials = [material_for(study, obj) for obj in faces.objects]
    if len(items) == 1:
        obj = faces.objects[0]
        volume = mesh_part(
            items[0]["shape"],
            by_object.get(obj["ref"], []),
            study.mesh_size_mm or default_size(items[0]["shape"]),
            timeout=timeout,
        )
        volume.part_names = (obj["ref"],)
        volume.part_of = np.zeros(len(volume.tets), dtype=np.int64)
        return volume, materials
    meshes = [
        mesh_part(
            item["shape"],
            by_object.get(obj["ref"], []),
            study.mesh_size_mm or default_size(item["shape"]),
            timeout=timeout,
        )
        for item, obj in zip(items, faces.objects)
    ]
    return combine(meshes, [obj["ref"] for obj in faces.objects]), materials


def mesh_stats(volume: VolumeMesh, study: Study) -> dict[str, Any]:
    return {
        "nodes": volume.node_count,
        "elements": volume.element_count,
        "boundary_triangles": int(len(volume.boundary)),
        "dofs": 3 * volume.node_count,
        "size_mm": round(float(study.mesh_size_mm or volume.max_h), 6),
        "straightened": volume.straightened,
        "seconds": round(volume.seconds, 3),
        "parts": list(volume.part_names),
        "domains": volume.domains,
    }


def density_of_element(
    part_of: Any, materials: list[Material]
) -> np.ndarray:
    density = np.asarray([material.density for material in materials], dtype=float)
    return density[np.asarray(part_of, dtype=np.int64)]


__all__ = [
    "default_size",
    "density_of_element",
    "material_for",
    "mesh_stats",
    "mesh_study",
]