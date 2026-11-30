# -*- coding: utf-8 -*-
"""CNC milling rules that the current measurements can support."""
from __future__ import annotations

from typing import Any

from .rules_common import min_wall_finding
from .types import NOT_CHECKED, Finding, finding


def cnc_findings(
    totals: dict[str, Any], options: dict[str, Any]
) -> list[Finding]:
    return [
        min_wall_finding(totals, options, "cnc.min_wall"),
        finding(
            "cnc.tool_access",
            NOT_CHECKED,
            "当前没有刀具有效可达性/深腔分析；请人工核对深宽比和让刀空间。",
        ),
        finding(
            "cnc.internal_corner",
            NOT_CHECKED,
            "当前不区分内凹圆柱面与孔，无法可靠判定内角半径。",
        ),
        finding(
            "cnc.pocket_depth",
            NOT_CHECKED,
            "当前没有腔深/槽宽测量。",
        ),
    ]


__all__ = ["cnc_findings"]