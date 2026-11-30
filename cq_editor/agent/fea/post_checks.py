# -*- coding: utf-8 -*-
"""Stress safety factors, acceptance checks and findings."""
from __future__ import annotations

from typing import Any, Sequence

from .materials import Material
from .netgen_mesh import VolumeMesh


def stress_factor(peak: float, material: Material) -> float | None:
    return material.yield_strength / peak if peak > 0 else None


def check_record(
    label: str,
    kind: str,
    value: float,
    limit: float,
    where: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ratio = value / limit if limit > 0 else 0.0
    status = "passes" if ratio <= 0.9 else "close" if ratio <= 1.0 else "fails"
    return {
        "kind": kind,
        "label": label,
        "value": round(float(value), 6),
        "limit": round(float(limit), 6),
        "ratio": round(float(ratio), 6),
        "status": status,
        **({"where": where} if where else {}),
    }


def face_ids(volume: VolumeMesh, refs: Sequence[str]) -> set[int]:
    """Resolves displacement-check face refs, including a bare ``face:n``."""
    found: set[int] = set()
    for ref in refs:
        text = str(ref).strip()
        matches = [
            target.id
            for target in volume.faces.values()
            if text in (target.ref, target.short_ref)
        ]
        if not matches and text.startswith("face:"):
            matches = [
                target.id
                for target in volume.faces.values()
                if target.ref.endswith("/" + text)
            ]
        if not matches:
            raise ValueError("位移检查未找到面引用：{}".format(ref))
        if len(matches) > 1:
            raise ValueError("位移检查的面引用不唯一：{}".format(ref))
        found.update(matches)
    return found


def findings(
    peak: float,
    material: Material,
    margin: float,
    max_displacement: float,
    diagonal: float,
    gauss_max: float,
) -> list[dict[str, Any]]:
    factor = stress_factor(peak, material)
    found: list[dict[str, Any]] = []
    if factor is not None and factor < 1.0:
        found.append(
            {
                "severity": "error",
                "code": "yields",
                "message": "最大 von Mises {:.3g} MPa 超过屈服 {:.3g} MPa".format(
                    peak, material.yield_strength
                ),
            }
        )
    elif factor is not None and factor < margin:
        found.append(
            {
                "severity": "warning",
                "code": "low_margin",
                "message": "安全系数 {:.3g} 低于目标 {:.3g}".format(factor, margin),
            }
        )
    if max_displacement > 0.01 * diagonal:
        found.append(
            {
                "severity": "warning",
                "code": "large_displacement",
                "message": "最大位移超过模型尺寸的 1%，小变形假设开始失真",
            }
        )
    if gauss_max > 1.5 * max(peak, 1e-12):
        found.append(
            {
                "severity": "warning",
                "code": "peak_concentration",
                "message": "积分点峰值明显高于节点峰值，尖角或夹具处应力可能未收敛",
            }
        )
    return found


__all__ = ["check_record", "face_ids", "findings", "stress_factor"]