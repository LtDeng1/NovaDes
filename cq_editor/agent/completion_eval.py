# -*- coding: utf-8 -*-
"""Evaluation and user-facing text for the completion contract.

Split from :mod:`completion` to keep both modules under the line limit; the
tracker and its public re-exports stay in ``completion.py``.
"""
from __future__ import annotations

from typing import Any

_ORDER = ("generation", "geometry", "constraints")


def evaluate_completion(
    tracker: Any,
    context: Any,
    constraints: Any,
) -> dict[str, Any]:
    data = context if isinstance(context, dict) else {}
    current = str(data.get("revision") or "")
    last_success = str(data.get("last_success_revision") or "")
    modified = bool(getattr(tracker, "modified", False))
    generation = _generation_status(
        getattr(tracker, "run_evidence", None), current, last_success, modified
    )
    geometry = _geometry_status(
        getattr(tracker, "geometry_evidence", None), current, modified
    )
    constraints_status = _constraints_status(
        getattr(tracker, "acceptance_evidence", None), constraints, current
    )
    statuses = {
        "generation": generation,
        "geometry": geometry,
        "constraints": constraints_status,
    }
    missing = [
        key for key in _ORDER if modified and not statuses[key]["ok"]
    ]
    ok = not modified or not missing
    return {
        "required": modified,
        "ok": ok,
        "modified": modified,
        "generation": generation,
        "geometry": geometry,
        "constraints": constraints_status,
        "missing": missing,
        "nudges": int(getattr(tracker, "nudges", 0) or 0),
        "notice": completed_line(generation, geometry, constraints_status)
        if ok and modified
        else "",
        "message": incomplete_line(generation, geometry, constraints_status)
        if modified and not ok
        else "",
    }


def _generation_status(
    evidence: dict[str, Any] | None,
    current: str,
    last_success: str,
    required: bool,
) -> dict[str, Any]:
    if evidence is None:
        if not required:
            return _status(
                "not_required", True, "本次运行未修改模型", "生成不适用"
            )
        return _status("not_run", False, "脚本尚未成功运行", "尚未运行")
    revision = str(evidence.get("revision") or "")
    if not evidence.get("ok"):
        return _status("failed", False, "最近一次脚本运行失败", "生成失败")
    if current and revision and revision != current:
        return _status(
            "stale",
            False,
            "运行后脚本又被修改，模型版本已过期",
            "模型版本不一致",
            revision=revision,
            model_revision=current,
        )
    if current and last_success and last_success != current:
        return _status(
            "stale",
            False,
            "编辑器脚本与最近成功渲染的模型不一致",
            "模型版本不一致",
            revision=current,
            model_revision=last_success,
        )
    return _status(
        "passed",
        True,
        "脚本已成功运行，模型版本一致",
        "生成成功",
        revision=current or revision,
        model_revision=last_success or revision,
    )


def _geometry_status(
    evidence: dict[str, Any] | None, current: str, required: bool
) -> dict[str, Any]:
    if evidence is None:
        if not required:
            return _status(
                "not_required", True, "本次运行未修改模型", "几何不适用"
            )
        return _status(
            "not_checked", False, "尚未对当前模型做独立几何检查", "几何未检查"
        )
    version = evidence.get("model_version")
    if isinstance(version, dict) and not _version_matches(version, current):
        return _status(
            "stale",
            False,
            "几何检查对应的模型版本已过期",
            "几何检查版本过期",
            source=evidence.get("source") or "",
        )
    if not evidence.get("ok"):
        return _status(
            "failed",
            False,
            "独立几何检查未通过",
            "几何未通过",
            source=evidence.get("source") or "",
        )
    if not _version_matches(version, current):
        return _status(
            "stale",
            False,
            "几何检查结果没有可验证的模型版本",
            "几何检查版本未验证",
            source=evidence.get("source") or "",
        )
    return _status(
        "passed",
        True,
        "独立几何检查通过",
        "几何通过",
        source=evidence.get("source") or "",
    )


def _constraints_status(
    evidence: dict[str, Any] | None, constraints: Any, current: str
) -> dict[str, Any]:
    data = constraints if isinstance(constraints, dict) else {}
    dimensions = (
        data.get("dimensions") if isinstance(data.get("dimensions"), list) else []
    )
    required = bool(dimensions) or evidence is not None
    if not required:
        return _status(
            "not_required", True, "用户未给出可验收的尺寸/约束", "用户约束不适用"
        )
    if evidence is None:
        return _status(
            "not_checked",
            False,
            "用户给出了尺寸/验收要求，但尚未调用 check_acceptance",
            "用户约束未验收",
        )
    version = evidence.get("model_version")
    if isinstance(version, dict) and not _version_matches(version, current):
        return _status(
            "stale",
            False,
            "验收结果对应的模型版本已过期",
            "用户约束版本过期",
            source=evidence.get("source") or "",
        )
    if not evidence.get("ok"):
        return _status(
            "failed",
            False,
            "用户约束验收未通过",
            "用户约束未通过",
            source=evidence.get("source") or "",
        )
    if not _version_matches(version, current):
        return _status(
            "stale",
            False,
            "验收结果没有可验证的模型版本",
            "用户约束版本未验证",
            source=evidence.get("source") or "",
        )
    return _status(
        "passed",
        True,
        "用户约束验收通过",
        "用户约束通过",
        source=evidence.get("source") or "",
    )


def _version_matches(version: Any, current: str) -> bool:
    if not isinstance(version, dict):
        return not current
    if not version.get("version_verified") or not version.get("model_current"):
        return False
    script = str(version.get("script_revision") or "")
    if current and script != current:
        return False
    return True


def _status(
    state: str, ok: bool, message: str, label: str, **extra: Any
) -> dict[str, Any]:
    return {
        "state": state,
        "ok": bool(ok),
        "message": message,
        "label": label,
        **extra,
    }


# ----------------------------------------------------------------------
# Text for the model / UI
# ----------------------------------------------------------------------
def completed_line(
    generation: dict[str, Any],
    geometry: dict[str, Any],
    constraints: dict[str, Any],
) -> str:
    return "任务完成 · {} · {} · {}".format(
        generation["label"], geometry["label"], constraints["label"]
    )


def incomplete_line(
    generation: dict[str, Any],
    geometry: dict[str, Any],
    constraints: dict[str, Any],
) -> str:
    parts = [
        item["message"]
        for item in (generation, geometry, constraints)
        if not item["ok"]
    ]
    return "任务未完成：{}。请继续修复，完成前不要导出或宣称成功。".format(
        "；".join(parts) or "完成条件未满足"
    )


def completion_nudge(
    generation: dict[str, Any],
    geometry: dict[str, Any],
    constraints: dict[str, Any],
) -> str:
    lines = ["【完成契约检查：任务尚未完成】"]
    for item in (generation, geometry, constraints):
        if item["state"] == "not_required":
            continue
        lines.append("- {}：{}".format(item["label"], item["message"]))
    lines.append(
        "请继续修复并补齐检查：先运行当前脚本；再对当前模型调用 "
        "inspect_geometry 或 check_geometry；用户给出尺寸/验收条件时调用 "
        "check_acceptance 并全部通过。"
    )
    lines.append(
        "如果确实无法完成，请明确说明阻塞原因和未验证项，不要声称已完成。"
    )
    return "\n".join(lines)


__all__ = [
    "completed_line",
    "completion_nudge",
    "evaluate_completion",
    "incomplete_line",
]