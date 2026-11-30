# -*- coding: utf-8 -*-
"""Study checks: stress and displacement acceptance criteria."""
from __future__ import annotations

import math
from typing import Any, Iterable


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


def _closed(raw: dict[str, Any], allowed: Iterable[str], where: str) -> None:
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


def parse_checks(raw: Any) -> tuple[dict[str, Any], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError("study.checks 必须是数组")
    found = []
    seen_stress = False
    for index, item in enumerate(raw):
        where = "checks[{}]".format(index)
        if not isinstance(item, dict):
            raise ValueError("{} 必须是对象".format(where))
        kind = str(item.get("kind") or "").strip().lower()
        if kind == "stress":
            if seen_stress:
                raise ValueError("checks 最多只能有一个 stress 检查")
            seen_stress = True
            _closed(item, ("kind", "label"), where)
            found.append(
                {"kind": "stress", "label": str(item.get("label") or "Stress")}
            )
        elif kind == "displacement":
            _closed(item, ("kind", "limit_mm", "faces", "label"), where)
            limit = _number(item.get("limit_mm"), where + ".limit_mm", positive=True)
            faces = _faces(item.get("faces"), where + ".faces") if item.get("faces") else ()
            found.append(
                {
                    "kind": "displacement",
                    "limit_mm": limit,
                    "faces": faces,
                    "label": str(item.get("label") or "Displacement"),
                }
            )
        else:
            raise ValueError("{} 的 kind 必须是 stress 或 displacement".format(where))
    return tuple(found)


__all__ = ["parse_checks"]