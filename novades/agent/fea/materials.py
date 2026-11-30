# -*- coding: utf-8 -*-
"""Isotropic material records and the bundled FEA material library."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

MATERIAL_KEYS = (
    "id",
    "name",
    "E_MPa",
    "nu",
    "yield_MPa",
    "density_t_per_mm3",
    "note",
)
_REQUIRED = ("E_MPa", "nu", "yield_MPa")


@dataclass(frozen=True)
class Material:
    """A linear-elastic, isotropic material in mm/N/MPa/t units."""

    id: str
    name: str
    E: float
    nu: float
    yield_strength: float
    density: float = 0.0
    source: str = "library"
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "E_MPa": self.E,
            "nu": self.nu,
            "yield_MPa": self.yield_strength,
            "density_t_per_mm3": self.density,
            "source": self.source,
            "note": self.note,
        }


def _positive(name: str, value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("{} 必须是数值".format(name)) from exc
    if not math.isfinite(number) or number <= 0:
        raise ValueError("{} 必须是大于 0 的有限数值".format(name))
    return number


def _ratio(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("nu 必须是数值") from exc
    if not math.isfinite(number) or not 0.0 <= number < 0.5:
        raise ValueError("nu 必须在 [0, 0.5) 内")
    return number


def library_path() -> Path:
    return (
        Path(__file__).resolve().parents[2]
        / "assets"
        / "fea"
        / "materials.json"
    )


@lru_cache(maxsize=1)
def load_library(path: str | None = None) -> dict[str, Material]:
    """Loads the bundled library, keyed by lower-case id and name."""
    target = Path(path) if path else library_path()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("无法读取材料库：{}".format(exc)) from exc
    rows = payload.get("materials") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("材料库必须包含非空 materials 数组")
    found: dict[str, Material] = {}
    for index, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise ValueError("材料库第 {} 项不是对象".format(index + 1))
        material = _build_material(raw, "library")
        for key in (material.id, material.name):
            found[str(key).strip().casefold()] = material
    return found


def _build_material(spec: dict[str, Any], source: str) -> Material:
    """Validates explicit E/nu/yield fields without consulting the library."""
    unknown = set(spec) - set(MATERIAL_KEYS) - {"source"}
    if unknown:
        raise ValueError("material 包含未知字段：{}".format(", ".join(sorted(unknown))))
    missing = [key for key in _REQUIRED if key not in spec]
    if missing:
        raise ValueError("material 缺少字段：{}".format(", ".join(missing)))
    name = str(spec.get("name") or spec.get("id") or "Custom").strip()
    if not name:
        raise ValueError("material.name 不能为空")
    density = spec.get("density_t_per_mm3", 0.0)
    try:
        density = float(density)
    except (TypeError, ValueError) as exc:
        raise ValueError("material.density_t_per_mm3 必须是数值") from exc
    if not math.isfinite(density) or density < 0:
        raise ValueError("material.density_t_per_mm3 必须是非负有限数值")
    return Material(
        id=str(spec.get("id") or name),
        name=name,
        E=_positive("material.E_MPa", spec["E_MPa"]),
        nu=_ratio(spec["nu"]),
        yield_strength=_positive("material.yield_MPa", spec["yield_MPa"]),
        density=density,
        source=str(spec.get("source") or source),
        note=str(spec.get("note") or ""),
    )


def material_from_spec(
    spec: Any, library: Mapping[str, Material] | None = None
) -> Material:
    """Parses a library id/name or a custom material object.

    A string or a name-only object is looked up in the library.  A custom
    object must give E_MPa, nu and yield_MPa; density is optional.
    """
    if isinstance(spec, str):
        books = library if library is not None else load_library()
        key = spec.strip().casefold()
        if not key or key not in books:
            raise ValueError("材料库中没有：{}".format(spec or "(空)"))
        return books[key]
    if not isinstance(spec, dict):
        raise ValueError("material 必须是材料库名称或对象")
    if not any(key in spec for key in _REQUIRED):
        books = library if library is not None else load_library()
        name = str(spec.get("id") or spec.get("name") or "").strip().casefold()
        if name and name in books:
            return books[name]
        raise ValueError(
            "自定义 material 必须给出 E_MPa、nu 和 yield_MPa；"
            "只给名称时请使用材料库 id"
        )
    return _build_material(spec, "study")


def material_summary(material: Material) -> dict[str, Any]:
    return material.as_dict()


__all__ = [
    "MATERIAL_KEYS",
    "Material",
    "library_path",
    "load_library",
    "material_from_spec",
    "material_summary",
]