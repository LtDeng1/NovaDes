# -*- coding: utf-8 -*-
"""Sheet-metal rules with explicit measurement limits."""
from __future__ import annotations

from typing import Any

from .rules_common import option
from .types import FAIL, NOT_CHECKED, PASS, Finding, finding


def sheet_findings(
    totals: dict[str, Any], options: dict[str, Any]
) -> list[Finding]:
    measured = totals.get("min_wall")
    target = option(options, "thickness")
    findings: list[Finding] = []
    if measured is None:
        findings.append(
            finding(
                "sheet.thickness",
                NOT_CHECKED,
                "没有可采样的平面面心，无法估计板厚。",
            )
        )
    elif target is None:
        findings.append(
            finding(
                "sheet.thickness",
                NOT_CHECKED,
                "实测采样厚度 {} mm；未提供 thickness，未判定。".format(
                    measured
                ),
                value=measured,
            )
        )
    else:
        tolerance = option(options, "tolerance")
        if tolerance is None:
            tolerance = max(0.05, target * 0.1)
        deviation = abs(float(measured) - target)
        findings.append(
            finding(
                "sheet.thickness",
                PASS if deviation <= tolerance else FAIL,
                "采样厚度 {} mm，目标 {}±{} mm；采样来自平面面心。".format(
                    measured, target, round(tolerance, 6)
                ),
                value=float(measured),
                limit=target,
            )
        )
    findings.append(
        finding(
            "sheet.bend_radius",
            NOT_CHECKED,
            "圆柱面半径集合为 {}；当前无法区分折弯圆角与孔，未判定。".format(
                totals.get("cylinder_radii") or []
            ),
        )
    )
    findings.append(
        finding(
            "sheet.hole_to_bend",
            NOT_CHECKED,
            "当前不测量孔到折弯线的距离。",
        )
    )
    findings.append(
        finding(
            "sheet.flat_pattern",
            NOT_CHECKED,
            "当前没有钣金展开/K 因子计算。",
        )
    )
    return findings


__all__ = ["sheet_findings"]