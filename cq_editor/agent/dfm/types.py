# -*- coding: utf-8 -*-
"""Small result types for the DFM checks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PASS = "pass"
FAIL = "fail"
WARNING = "warning"
NOT_CHECKED = "not_checked"

STATUSES = (PASS, FAIL, WARNING, NOT_CHECKED)


@dataclass(frozen=True)
class Finding:
    rule: str
    status: str
    detail: str
    value: float | None = None
    limit: float | None = None
    unit: str = "mm"
    refs: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        item: dict[str, Any] = {
            "rule": self.rule,
            "status": self.status,
            "detail": self.detail,
        }
        if self.value is not None:
            item["value"] = round(float(self.value), 6)
        if self.limit is not None:
            item["limit"] = round(float(self.limit), 6)
        if self.unit:
            item["unit"] = self.unit
        if self.refs:
            item["refs"] = list(self.refs)
        return item


def finding(
    rule: str,
    status: str,
    detail: str,
    value: float | None = None,
    limit: float | None = None,
    unit: str = "mm",
    refs: tuple[str, ...] = (),
) -> Finding:
    if status not in STATUSES:
        raise ValueError("未知的 DFM 状态：{}".format(status))
    return Finding(rule, status, detail, value, limit, unit, refs)


__all__ = [
    "FAIL",
    "Finding",
    "NOT_CHECKED",
    "PASS",
    "STATUSES",
    "WARNING",
    "finding",
]