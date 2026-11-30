# -*- coding: utf-8 -*-
"""User-facing delivery status derived from the accepted model revision.

The model badge answers "does the canvas match the script"; this module
answers "has *this* model been accepted, and what exactly failed".  It is pure
so the states and detail rows can be tested without Qt.  Acceptance rows keep
the target part, parameter origin, target, actual, deviation and tolerance so
the UI can show why a verdict was reached.
"""
from __future__ import annotations

from typing import Any

from .acceptance_format import display_number, number

STATE_LABELS = {
    "not_generated": "尚未生成",
    "pending": "已生成，待验收",
    "accepted": "验收通过",
    "failed": "有 {count} 项超差",
    "unchecked": "有 {count} 项未检查",
}
_STATUS_TEXT = {
    "passed": "通过",
    "failed": "超差",
    "not_checked": "未检查",
}


def _short(revision: Any) -> str:
    text = str(revision or "")
    return text[:8] if text else "-"


def _deviation(actual: Any, target: Any) -> float | None:
    measured = number(actual)
    expected = number(target)
    if measured is None or expected is None:
        return None
    return measured - expected


def _origin(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def acceptance_rows(accepted: Any) -> list[dict[str, Any]]:
    """Normalises stored criteria into rows the dialog can render."""
    data = accepted if isinstance(accepted, dict) else {}
    rows = []
    for item in data.get("criteria") or []:
        if not isinstance(item, dict):
            continue
        origin = _origin(item.get("origin"))
        criterion = _origin(item.get("criterion"))
        target = item.get("target")
        actual = item.get("actual")
        rows.append(
            {
                "label": str(item.get("label") or item.get("kind") or "检查项"),
                "kind": str(item.get("kind") or ""),
                "status": str(item.get("status") or ""),
                "status_label": _STATUS_TEXT.get(
                    str(item.get("status") or ""), "未检查"
                ),
                "target": target,
                "actual": actual,
                "deviation": _deviation(actual, target),
                "tolerance": item.get("tolerance"),
                "object": str(
                    item.get("object")
                    or origin.get("object")
                    or criterion.get("object")
                    or ""
                ),
                "parameter": str(origin.get("parameter") or ""),
                "detail": str(item.get("detail") or ""),
            }
        )
    return rows


def build_delivery_status(
    version: dict[str, Any] | None,
    accepted: dict[str, Any] | None = None,
    last_error: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derives "generated / accepted / failed" from version-bound evidence."""
    data = version if isinstance(version, dict) else {}
    evidence = accepted if isinstance(accepted, dict) else {}
    model = str(data.get("model_revision") or "")
    script = str(data.get("script_revision") or "")
    verified = bool(data.get("version_verified"))
    current = bool(data.get("model_current"))
    revision = str(evidence.get("revision") or "")
    rows = acceptance_rows(evidence)
    failed = int(evidence.get("failed") or 0)
    unchecked = int(evidence.get("unchecked") or 0)
    if evidence and not failed:
        failed = sum(1 for row in rows if row["status"] == "failed")
    if evidence and not unchecked:
        unchecked = sum(1 for row in rows if row["status"] == "not_checked")
    stale = bool(evidence and model and revision and revision != model)
    version_text = "模型版本 {}（{}） · 脚本版本 {} · 成功运行 {} 次".format(
        _short(model),
        "当前" if current else "过期",
        _short(script),
        int(data.get("successful_runs") or 0),
    )
    base = {
        "rows": rows,
        "summary": str(evidence.get("summary") or ""),
        "revision": revision,
        "script_revision": script,
        "model_revision": model,
        "model_current": current,
        "version_verified": verified,
        "stale": stale,
        "failed": failed,
        "unchecked": unchecked,
        "total": int(evidence.get("total") or len(rows)),
        "version_text": version_text,
        "last_error": str((last_error or {}).get("message") or ""),
        "acceptance_error": str(evidence.get("error") or ""),
    }
    if not verified or not model:
        return {
            **base,
            "state": "not_generated",
            "label": STATE_LABELS["not_generated"],
            "tone": "neutral",
            "detail": "还没有可交付的模型；请先运行脚本生成几何。",
        }
    if not current:
        return {
            **base,
            "state": "pending",
            "label": STATE_LABELS["pending"],
            "tone": "warning",
            "detail": "脚本 revision {} 已修改，画布模型 revision {} 尚未重新生成。".format(
                _short(script), _short(model)
            ),
        }
    if stale:
        return {
            **base,
            "state": "pending",
            "label": STATE_LABELS["pending"],
            "tone": "warning",
            "detail": "上次验收绑定 revision {}，与当前模型 revision {} 不一致；请重新验收。".format(
                _short(revision), _short(model)
            ),
        }
    if not evidence:
        return {
            **base,
            "state": "pending",
            "label": STATE_LABELS["pending"],
            "tone": "warning",
            "detail": "当前模型 revision {} 还没有本次验收记录。".format(
                _short(model)
            ),
        }
    if evidence.get("accepted") and not failed and not unchecked:
        detail = "当前模型 revision {} 已通过 {} 项验收。".format(
            _short(model), int(evidence.get("total") or len(rows))
        )
        return {
            **base,
            "state": "accepted",
            "label": STATE_LABELS["accepted"],
            "tone": "ok",
            "detail": detail,
        }
    if failed:
        return {
            **base,
            "state": "failed",
            "label": STATE_LABELS["failed"].format(count=failed),
            "tone": "error",
            "detail": "当前模型 revision {} 有 {} 项超差、{} 项未检查。".format(
                _short(model), failed, unchecked
            ),
        }
    if unchecked:
        return {
            **base,
            "state": "unchecked",
            "label": STATE_LABELS["unchecked"].format(count=unchecked),
            "tone": "warning",
            "detail": "当前模型 revision {} 有 {} 项未检查；未检查不等于符合要求。".format(
                _short(model), unchecked
            ),
        }
    return {
        **base,
        "state": "failed",
        "label": "验收未通过",
        "tone": "error",
        "detail": "当前模型 revision {} 的验收未通过：{}。".format(
            _short(model),
            base["last_error"]
            or base["acceptance_error"]
            or "没有逐项超差记录，请查看验收摘要或重新验收",
        ),
    }


def delivery_tooltip(status: dict[str, Any] | None) -> str:
    data = status if isinstance(status, dict) else {}
    lines = [
        "交付状态：{}".format(data.get("label") or "未知"),
        str(data.get("detail") or ""),
        str(data.get("version_text") or ""),
    ]
    if data.get("summary"):
        lines.append("验收摘要：" + str(data["summary"]))
    if data.get("last_error"):
        lines.append("最近错误：" + str(data["last_error"]))
    return "\n".join(line for line in lines if line)


def display_value(value: Any) -> str:
    """Formats a target/actual/deviation cell for the detail dialog."""
    numeric = number(value)
    if numeric is not None:
        return display_number(numeric)
    if value is None or value == "":
        return "-"
    return str(value)


__all__ = [
    "STATE_LABELS",
    "acceptance_rows",
    "build_delivery_status",
    "delivery_tooltip",
    "display_value",
]