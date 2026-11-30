# -*- coding: utf-8 -*-
"""3D-printing rules: overhang area and minimum wall."""
from __future__ import annotations

from typing import Any

from .rules_common import min_wall_finding, option
from .types import FAIL, NOT_CHECKED, PASS, WARNING, Finding, finding


def printing_findings(
    totals: dict[str, Any], options: dict[str, Any]
) -> list[Finding]:
    findings = [min_wall_finding(totals, options, "printing.min_wall")]
    fraction = totals.get("overhang_fraction")
    if fraction is None:
        findings.append(
            finding(
                "printing.overhang",
                NOT_CHECKED,
                "没有悬垂面积数据。",
            )
        )
    else:
        limit = option(options, "max_overhang_fraction")
        if limit is not None:
            status = PASS if float(fraction) <= limit else FAIL
            detail = (
                "悬垂面积占比 {}，上限 {}；已排除贴床底面。".format(
                    fraction, limit
                )
            )
        else:
            status = (
                PASS
                if float(fraction) <= 0.05
                else WARNING
                if float(fraction) <= 0.35
                else FAIL
            )
            detail = (
                "悬垂面积占比 {}（未给上限；0.05 以下通过，0.35 以上失败）；"
                "已排除贴床底面。".format(fraction)
            )
        findings.append(
            finding(
                "printing.overhang",
                status,
                detail,
                value=float(fraction),
                limit=limit,
                unit="",
            )
        )
    findings.append(
        finding(
            "printing.hole_compensation",
            NOT_CHECKED,
            "当前不计算打印孔径补偿；按材料/设备单独处理。",
        )
    )
    findings.append(
        finding(
            "printing.orientation",
            NOT_CHECKED,
            "当前不评估摆放方向对层间强度的影响。",
        )
    )
    return findings


__all__ = ["printing_findings"]