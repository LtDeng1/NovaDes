# -*- coding: utf-8 -*-
"""Named particle sets + prescribed boundary conditions for the SPH deck.

The solver fixes/constrains particles through ``%node_set`` (a named set of
particle UIDs) plus ``%boundary_spc`` / ``%boundary_velocity`` /
``%boundary_force`` (per-direction flag + value applied to that set).  A
``spc`` flag of 1 with value 0 holds a particle at its initial position in
that direction; ``1 1 1 / 0 0 0`` fully anchors it.  Sets are selected from
the filled lattice either by an axis-aligned region (metres) or by explicit
UIDs.  UIDs are 1-based in lattice order, matching ``deck_geometry`` rows.
The FFI token reader spans lines, so large ID lists are wrapped at <=240
chars per line (the solver line buffer is 256).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .common import SphError

_KINDS = ("spc", "velocity", "force")
_LINE_BUDGET = 240


@dataclass(frozen=True)
class NodeSetSpec:
    name: str
    region: tuple | None
    ids: tuple | None
    kind: str
    flag: tuple
    value: tuple


def _triple(raw: Any, where: str, integer: bool = False) -> tuple:
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise ValueError("{} 必须是三元数组".format(where))
    out = []
    for component in raw:
        number = float(component)
        if not np.isfinite(number):
            raise ValueError("{} 分量必须是有限数值".format(where))
        out.append(int(number) if integer else number)
    return tuple(out)


def _parse_one(raw: Any) -> NodeSetSpec:
    if not isinstance(raw, dict):
        raise ValueError("node_sets 元素必须是对象")
    name = str(raw.get("name") or "").strip()
    if not name:
        raise ValueError("node_set 必须提供非空 name")
    kind = str(raw.get("kind") or "spc").strip().lower()
    if kind not in _KINDS:
        raise ValueError("node_set kind 必须是 spc/velocity/force")
    region = raw.get("region")
    ids = raw.get("ids")
    if (region is None) == (ids is None):
        raise ValueError("node_set {} 必须且只能提供 region 或 ids 之一".format(name))
    parsed_region = None
    if region is not None:
        if not isinstance(region, dict):
            raise ValueError("node_set region 必须是 {{min,max}} 对象")
        lo = _triple(region.get("min"), "region.min")
        hi = _triple(region.get("max"), "region.max")
        if any(lo[a] > hi[a] for a in range(3)):
            raise ValueError("node_set region.min 不能大于 region.max")
        parsed_region = (lo, hi)
    parsed_ids = None
    if ids is not None:
        if not isinstance(ids, (list, tuple)) or not ids:
            raise ValueError("node_set ids 必须是非空正整数数组")
        parsed_ids = tuple(int(value) for value in ids)
        if any(value < 1 for value in parsed_ids):
            raise ValueError("node_set ids 必须是正整数（UID 从 1 起）")
    flag = _triple(raw.get("flag", [1, 1, 1]), "flag", integer=True)
    if any(component not in (0, 1) for component in flag):
        raise ValueError("node_set flag 分量必须是 0 或 1")
    value = _triple(raw.get("value", [0, 0, 0]), "value")
    return NodeSetSpec(name, parsed_region, parsed_ids, kind, flag, value)


def parse_node_sets(raw: Any) -> list[NodeSetSpec]:
    """Validates the study ``node_sets`` list (empty when absent)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("node_sets 必须是数组")
    specs = [_parse_one(item) for item in raw]
    names = [spec.name for spec in specs]
    if len(set(names)) != len(names):
        raise ValueError("node_sets name 不能重复")
    return specs


def select_uids(points_m: np.ndarray, spec: NodeSetSpec) -> list[int]:
    """1-based UIDs of the particles belonging to ``spec``."""
    count = int(len(points_m))
    if spec.ids is not None:
        if any(uid > count for uid in spec.ids):
            raise SphError("node_set {} 的 ids 超出粒子数 {}".format(spec.name, count))
        return sorted(set(spec.ids))
    lo, hi = spec.region
    mask = np.all(points_m >= np.asarray(lo), axis=1) & np.all(
        points_m <= np.asarray(hi), axis=1
    )
    uids = (np.flatnonzero(mask) + 1).tolist()
    if not uids:
        raise SphError("node_set {} 的区域未选中任何粒子".format(spec.name))
    return uids


def _id_lines(uids: list[int]) -> list[str]:
    lines: list[str] = []
    current = ""
    for uid in uids:
        token = str(uid)
        if current and len(current) + 1 + len(token) > _LINE_BUDGET:
            lines.append(current)
            current = token
        else:
            current = token if not current else current + " " + token
    if current:
        lines.append(current)
    return lines


def node_set_cards(
    points_m: np.ndarray, specs: list[NodeSetSpec]
) -> tuple[list[str], dict[str, Any]]:
    """Deck lines (%node_set + %boundary_<kind>) and a report info dict."""
    if not specs:
        return [], {"node_set_count": 0, "constrained_particles": 0, "node_sets": []}
    lines: list[str] = []
    sets: list[dict[str, Any]] = []
    total = 0
    for spec in specs:
        uids = select_uids(points_m, spec)
        total += len(uids)
        lines += ["%node_set", "1", "{} {}".format(spec.name, len(uids))]
        lines += _id_lines(uids)
        flag = " ".join(str(component) for component in spec.flag)
        value = " ".join("{:.10g}".format(component) for component in spec.value)
        lines += [
            "%boundary_{}".format(spec.kind), "1",
            "{} {} {}".format(spec.name, flag, value),
        ]
        sets.append({"name": spec.name, "count": len(uids), "kind": spec.kind})
    info = {
        "node_set_count": len(specs),
        "constrained_particles": total,
        "node_sets": sets,
    }
    return lines, info


__all__ = ["NodeSetSpec", "node_set_cards", "parse_node_sets", "select_uids"]