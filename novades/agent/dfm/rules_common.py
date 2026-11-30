# -*- coding: utf-8 -*-
"""Shared DFM options and general part rules."""
from __future__ import annotations

from typing import Any

from .types import FAIL, NOT_CHECKED, PASS, Finding, finding

PROCESSES = ("cnc", "sheet", "molding", "printing")


def option(options: dict[str, Any], key: str) -> float | None:
    value = (options or {}).get(key)
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def min_wall_finding(
    totals: dict[str, Any], options: dict[str, Any], rule: str
) -> Finding:
    measured = totals.get("min_wall")
    limit = option(options, "min_wall")
    if measured is None:
        return finding(
            rule,
            NOT_CHECKED,
            "没有可采样的平面面心，无法估计局部最小壁厚。",
        )
    if limit is None:
        return finding(
            rule,
            NOT_CHECKED,
            "实测采样最小壁厚 {} mm；未提供 min_wall，未判定。".format(
                measured
            ),
            value=measured,
        )
    status = PASS if float(measured) >= limit else FAIL
    return finding(
        rule,
        status,
        "采样最小壁厚 {} mm，下限 {} mm；这是面心射线采样，不是全场最小值。"
        .format(measured, limit),
        value=measured,
        limit=limit,
    )


def common_findings(totals: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    objects = int(totals.get("object_count") or 0)
    solids = int(totals.get("solid_count") or 0)
    findings.append(
        finding(
            "part.objects",
            PASS if objects > 0 else FAIL,
            "检查到 {} 个对象、{} 个实体。".format(objects, solids),
            value=objects,
        )
    )
    if objects:
        findings.append(
            finding(
                "part.valid",
                PASS if totals.get("valid") else FAIL,
                "B-rep 有效性：{}。".format(
                    "通过" if totals.get("valid") else "失败"
                ),
            )
        )
    inside_out = totals.get("inside_out") or []
    findings.append(
        finding(
            "part.inside_out",
            FAIL if inside_out else PASS,
            (
                "这些对象体积为负（可能内外翻转）：{}".format(
                    "、".join(inside_out)
                )
                if inside_out
                else "没有发现负体积对象。"
            ),
        )
    )
    signed = totals.get("signed_volume")
    if signed is not None:
        findings.append(
            finding(
                "part.signed_volume",
                PASS if float(signed) > 0 else FAIL,
                "带符号总体积 {} mm³。".format(signed),
                value=float(signed),
                unit="mm³",
            )
        )
    return findings


__all__ = [
    "PROCESSES",
    "common_findings",
    "min_wall_finding",
    "option",
]