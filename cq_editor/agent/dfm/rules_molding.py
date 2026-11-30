# -*- coding: utf-8 -*-
"""Injection-molding rules with a rough wall-uniformity proxy."""
from __future__ import annotations

from typing import Any

from .rules_common import min_wall_finding, option
from .types import NOT_CHECKED, PASS, WARNING, Finding, finding


def molding_findings(
    totals: dict[str, Any], options: dict[str, Any]
) -> list[Finding]:
    findings = [min_wall_finding(totals, options, "molding.min_wall")]
    measured = totals.get("min_wall")
    estimate = totals.get("estimated_thickness")
    ratio_limit = option(options, "max_wall_ratio") or 1.5
    if measured and estimate and float(measured) > 0:
        ratio = max(float(measured), float(estimate)) / min(
            float(measured), float(estimate)
        )
        findings.append(
            finding(
                "molding.wall_uniformity",
                WARNING if ratio > ratio_limit else PASS,
                "面心最小壁厚 {} mm 与 2V/A 估计 {} mm 的比值 {:.2f}"
                "（阈值 {}）；这是粗略均匀性提示。".format(
                    measured, estimate, ratio, ratio_limit
                ),
                value=ratio,
                limit=ratio_limit,
                unit="",
            )
        )
    else:
        findings.append(
            finding(
                "molding.wall_uniformity",
                NOT_CHECKED,
                "缺少壁厚或 2V/A 估计，无法判断均匀性。",
            )
        )
    max_wall = option(options, "max_wall")
    if max_wall is not None and estimate is not None:
        findings.append(
            finding(
                "molding.thick_section",
                PASS if float(estimate) <= max_wall else WARNING,
                "2V/A 估计 {} mm，目标上限 {} mm；厚实心区可能缩痕。".format(
                    estimate, max_wall
                ),
                value=float(estimate),
                limit=max_wall,
            )
        )
    else:
        findings.append(
            finding(
                "molding.thick_section",
                NOT_CHECKED,
                "未提供 max_wall；无法判断厚实心区。",
            )
        )
    findings.append(
        finding(
            "molding.draft",
            NOT_CHECKED,
            "当前没有拔模角测量。",
        )
    )
    findings.append(
        finding(
            "molding.undercut",
            NOT_CHECKED,
            "当前没有倒扣/滑块分析。",
        )
    )
    return findings


__all__ = ["molding_findings"]