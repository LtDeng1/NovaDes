# -*- coding: utf-8 -*-
"""Validated linear-static study input for a part or a bonded assembly."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from .materials import Material, material_from_spec
from .study_checks import parse_checks
from .study_io import read_study_json

STUDY_KEYS = (
    "fixtures",
    "loads",
    "mesh",
    "material",
    "parts",
    "connections",
    "contact_tolerance_mm",
    "margin",
    "checks",
)
LOAD_TYPES = ("force", "pressure", "gravity", "acceleration")


@dataclass(frozen=True)
class Fixture:
    faces: tuple[str, ...]
    type: str = "fixed"


@dataclass(frozen=True)
class Load:
    faces: tuple[str, ...]
    type: str
    vector: tuple[float, float, float] = (0.0, 0.0, 0.0)
    pressure: float = 0.0
    body: bool = False


@dataclass(frozen=True)
class Connection:
    a: str
    b: str
    faces_a: tuple[str, ...]
    faces_b: tuple[str, ...]


@dataclass(frozen=True)
class Study:
    fixtures: tuple[Fixture, ...]
    loads: tuple[Load, ...]
    mesh_size_mm: float
    material: Material | None
    part_materials: Mapping[str, Material]
    connections: tuple[Connection, ...]
    contact_tolerance_mm: float
    margin: float
    checks: tuple[dict[str, Any], ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "fixtures": [
                {"faces": list(item.faces), "type": item.type}
                for item in self.fixtures
            ],
            "loads": [
                {
                    "faces": list(item.faces),
                    "type": item.type,
                    **(
                        {"vector_g": list(item.vector)}
                        if item.type in ("gravity", "acceleration")
                        else {"vector_N": list(item.vector)}
                        if item.type == "force"
                        else {"pressure_MPa": item.pressure}
                    ),
                }
                for item in self.loads
            ],
            "mesh": {"size_mm": self.mesh_size_mm},
            "material": self.material.as_dict() if self.material else None,
            "parts": {
                key: value.as_dict() for key, value in self.part_materials.items()
            },
            "connections": [
                {
                    "between": [item.a, item.b],
                    "type": "bonded",
                    "faces_a": list(item.faces_a),
                    "faces_b": list(item.faces_b),
                }
                for item in self.connections
            ],
            "contact_tolerance_mm": self.contact_tolerance_mm,
            "margin": self.margin,
            "checks": [dict(item) for item in self.checks],
        }


def _number(value: Any, where: str, *, positive: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("{} 必须是数值".format(where)) from exc
    if not math.isfinite(number):
        raise ValueError("{} 必须是有限数值".format(where))
    if positive and number <= 0:
        raise ValueError("{} 必须大于 0".format(where))
    return number


def _vector(value: Any, where: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError("{} 必须是三个数值的数组".format(where))
    return tuple(_number(item, where) for item in value)  # type: ignore[return-value]


def _closed(raw: Mapping[str, Any], allowed: Iterable[str], where: str) -> None:
    unknown = set(raw) - set(allowed)
    if unknown:
        raise ValueError("{} 包含未知字段：{}".format(where, ", ".join(sorted(unknown))))


def _faces(raw: Any, where: str) -> tuple[str, ...]:
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)) or not raw:
        raise ValueError("{} 必须是非空面引用数组".format(where))
    values = tuple(str(item).strip() for item in raw if str(item).strip())
    if len(values) != len(raw):
        raise ValueError("{} 不能包含空面引用".format(where))
    return values


def parse_fixtures(raw: Any) -> tuple[Fixture, ...]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("study.fixtures 必须是非空数组")
    found = []
    for index, item in enumerate(raw):
        where = "fixtures[{}]".format(index)
        if not isinstance(item, dict):
            raise ValueError("{} 必须是对象".format(where))
        _closed(item, ("faces", "type"), where)
        kind = str(item.get("type") or "fixed").strip().lower()
        if kind not in ("fixed", "roller"):
            raise ValueError("{} 的 type 必须是 fixed 或 roller".format(where))
        found.append(Fixture(_faces(item.get("faces"), where + ".faces"), kind))
    return tuple(found)


def parse_loads(raw: Any) -> tuple[Load, ...]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("study.loads 必须是非空数组")
    found = []
    for index, item in enumerate(raw):
        where = "loads[{}]".format(index)
        if not isinstance(item, dict):
            raise ValueError("{} 必须是对象".format(where))
        kind = str(item.get("type") or "").strip().lower()
        if kind not in LOAD_TYPES:
            raise ValueError("{} 的 type 必须是 {}".format(where, ", ".join(LOAD_TYPES)))
        body = kind in ("gravity", "acceleration")
        allowed = (
            ("type", "vector_g")
            if body
            else ("faces", "type", "vector_N")
            if kind == "force"
            else ("faces", "type", "pressure_MPa")
        )
        _closed(item, allowed, where)
        if body:
            vector = _vector(item.get("vector_g"), where + ".vector_g")
            if not any(vector):
                raise ValueError("{} 的 vector_g 不能为零".format(where))
            found.append(Load((), kind, vector=vector, body=True))
            continue
        faces = _faces(item.get("faces"), where + ".faces")
        if kind == "force":
            vector = _vector(item.get("vector_N"), where + ".vector_N")
            if not any(vector):
                raise ValueError("{} 的 vector_N 不能为零".format(where))
            found.append(Load(faces, kind, vector=vector))
        else:
            pressure = _number(item.get("pressure_MPa"), where + ".pressure_MPa")
            if pressure == 0:
                raise ValueError("{} 的 pressure_MPa 不能为零".format(where))
            found.append(Load(faces, kind, pressure=pressure))
    return tuple(found)


def parse_connections(raw: Any) -> tuple[Connection, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError("study.connections 必须是数组")
    found = []
    for index, item in enumerate(raw):
        where = "connections[{}]".format(index)
        if not isinstance(item, dict):
            raise ValueError("{} 必须是对象".format(where))
        _closed(item, ("between", "type", "faces_a", "faces_b"), where)
        kind = str(item.get("type") or "bonded").strip().lower()
        if kind != "bonded":
            raise ValueError("{} 只支持 bonded；不绑定时省略该连接".format(where))
        pair = item.get("between")
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("{} 的 between 必须是两个零件".format(where))
        a, b = (str(pair[0]).strip(), str(pair[1]).strip())
        if not a or not b or a == b:
            raise ValueError("{} 的 between 必须是两个不同零件".format(where))
        found.append(
            Connection(
                a,
                b,
                _faces(item.get("faces_a"), where + ".faces_a"),
                _faces(item.get("faces_b"), where + ".faces_b"),
            )
        )
    return tuple(found)


def parse_study(value: Any) -> Study:
    """Parses the JSON study object; every error names the field."""
    if isinstance(value, (str, Path)):
        value = read_study_json(value)
    if not isinstance(value, dict):
        raise ValueError("study 必须是对象、JSON 字符串或文件路径")
    _closed(value, STUDY_KEYS, "study")
    fixtures = parse_fixtures(value.get("fixtures"))
    loads = parse_loads(value.get("loads"))
    material = (
        material_from_spec(value["material"]) if value.get("material") is not None else None
    )
    parts_raw = value.get("parts") or {}
    if not isinstance(parts_raw, dict):
        raise ValueError("study.parts 必须是对象")
    part_materials = {
        str(key): material_from_spec(spec) for key, spec in parts_raw.items()
    }
    mesh_raw = value.get("mesh") or {}
    if not isinstance(mesh_raw, dict):
        raise ValueError("study.mesh 必须是对象")
    _closed(mesh_raw, ("size_mm",), "mesh")
    mesh_size = (
        _number(mesh_raw["size_mm"], "mesh.size_mm", positive=True)
        if mesh_raw.get("size_mm") is not None
        else 0.0
    )
    tolerance = _number(
        value.get("contact_tolerance_mm", 0.1),
        "contact_tolerance_mm",
        positive=True,
    )
    margin = _number(value.get("margin", 2.0), "margin")
    if margin < 1.0:
        raise ValueError("margin 必须大于等于 1")
    return Study(
        fixtures=fixtures,
        loads=loads,
        mesh_size_mm=mesh_size,
        material=material,
        part_materials=part_materials,
        connections=parse_connections(value.get("connections")),
        contact_tolerance_mm=tolerance,
        margin=margin,
        checks=parse_checks(value.get("checks")),
    )


__all__ = [
    "Connection",
    "Fixture",
    "Load",
    "STUDY_KEYS",
    "Study",
    "parse_checks",
    "parse_connections",
    "parse_fixtures",
    "parse_loads",
    "parse_study",
]