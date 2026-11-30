# -*- coding: utf-8 -*-
"""Model version binding for inspection, acceptance and export.

A geometric report is only meaningful for the model revision that was
rendered, not for whatever script the editor happens to hold now.  The host
records the revision of the last successful render and this module compares it
with the live script revision: inspection reports carry the version they were
measured on, and export refuses a script/model mismatch instead of writing a
file that does not match the visible geometry.
"""
from __future__ import annotations

from typing import Any


def version_info(
    script_revision: str,
    model_revision: str,
    successful_runs: int = 0,
    successful_at: float = 0.0,
) -> dict[str, Any]:
    script = str(script_revision or "")
    model = str(model_revision or "")
    return {
        "script_revision": script,
        "model_revision": model,
        "model_current": bool(model) and (not script or script == model),
        "version_verified": bool(model),
        "successful_runs": max(0, int(successful_runs or 0)),
        "successful_at": float(successful_at or 0.0),
    }


def export_version_error(version: dict[str, Any]) -> dict[str, Any] | None:
    """Returns an error only for a known script/model mismatch.

    When no successful render has been recorded (an imported/restored tree),
    the host cannot prove staleness; export is allowed and the result carries
    ``version_verified: false`` instead of pretending the check passed.
    """
    script = str(version.get("script_revision") or "")
    model = str(version.get("model_revision") or "")
    if not model or not script or model == script:
        return None
    return {
        "ok": False,
        "error": "model_stale",
        "message": (
            "当前脚本（revision {}）与最近一次成功渲染的模型（revision {}，"
            "第 {} 次成功运行）不一致。请先运行脚本，让画布与脚本同步后再导出。"
        ).format(
            script,
            model,
            version.get("successful_runs") or 0,
        ),
        "script_revision": script,
        "model_revision": model,
        "model_version": dict(version),
        "hint": "run_current_script",
    }


def reference_version_error(version: Any, expected: str = "") -> dict[str, Any] | None:
    snapshot = version if isinstance(version, dict) else {}
    stale = export_version_error(snapshot)
    if stale:
        return stale
    if expected and snapshot.get("model_revision") != expected:
        return {
            "ok": False,
            "error": "reference_model_changed",
            "message": "引用所属模型版本已变化，请在当前模型重新选择特征。",
            "expected_model_revision": expected,
            "model_version": snapshot,
        }
    return None


def version_note(version: dict[str, Any]) -> str:
    """One-line human/model readable status for tool output."""
    if not version.get("version_verified"):
        return "未记录成功渲染的模型版本；检查结果无法绑定到具体运行。"
    if not version.get("model_current"):
        return "脚本在最近一次成功运行后已被修改；检查结果对应旧模型，导出会被拒绝。"
    return "检查结果绑定最近一次成功运行（revision {}）。".format(
        version.get("model_revision")
    )


__all__ = ["export_version_error", "version_info", "version_note"]