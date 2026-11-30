# -*- coding: utf-8 -*-
"""Process-wide DFM report: measurements, cited rules and honest gaps."""
from __future__ import annotations

from typing import Any, Iterable

from .measure import measure_items
from .rules import PROCESSES, common_findings, process_findings
from .types import FAIL, NOT_CHECKED, PASS, WARNING

PROCESS_LABELS = {
    "cnc": "CNC 铣削",
    "sheet": "钣金",
    "molding": "注塑",
    "printing": "3D 打印",
}


def check_dfm(
    items: Iterable[dict[str, Any]],
    process: str,
    options: dict[str, Any] | None = None,
    cancel: Any = None,
) -> dict[str, Any]:
    """Measures the model then applies one process's general rules.

    ``ok`` means the analysis completed; a design finding is reported in
    ``has_failures`` / ``findings`` rather than turning the call into an error.
    """
    name = str(process or "").strip().lower()
    if name not in PROCESSES:
        return {
            "ok": False,
            "error": "unknown_process",
            "message": "未知工艺「{}」；可用：{}。".format(
                process or "(空)", "、".join(PROCESSES)
            ),
        }
    values = options if isinstance(options, dict) else {}
    angle = values.get("overhang_deg", 45.0)
    try:
        angle = float(angle)
    except (TypeError, ValueError):
        angle = 45.0
    measurement = measure_items(
        items,
        include_overhang=name == "printing",
        overhang_deg=angle,
        cancel=cancel,
    )
    if not measurement.get("ok"):
        return measurement
    totals = measurement.get("totals") or {}
    findings = [
        *common_findings(totals),
        *process_findings(name, totals, values),
    ]
    failed = [item for item in findings if item.status == FAIL]
    warnings = [item for item in findings if item.status == WARNING]
    unchecked = [item for item in findings if item.status == NOT_CHECKED]
    passed = [item for item in findings if item.status == PASS]
    return {
        "ok": True,
        "process": name,
        "process_label": PROCESS_LABELS.get(name, name),
        "options": dict(values),
        "measurements": {
            "totals": totals,
            "objects": measurement.get("objects") or [],
            "errors": measurement.get("errors") or [],
            "truncated": bool(measurement.get("truncated")),
        },
        "findings": [item.as_dict() for item in findings],
        "failed": [item.rule for item in failed],
        "warnings": [item.rule for item in warnings],
        "not_checked": [item.rule for item in unchecked],
        "passed": [item.rule for item in passed],
        "summary": {
            "passed": len(passed),
            "failed": len(failed),
            "warnings": len(warnings),
            "not_checked": len(unchecked),
            "total": len(findings),
        },
        "has_failures": bool(failed),
        "has_warnings": bool(warnings),
        "disclaimer": (
            "通用设计规则，不是车间极限，也不构成 DFM 认证；"
            "未检查项必须单独报告。"
        ),
    }


__all__ = ["PROCESSES", "PROCESS_LABELS", "check_dfm"]