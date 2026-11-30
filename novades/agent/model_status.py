# -*- coding: utf-8 -*-
"""Pure model-version status used by the persistent status bar.

The status answers one question: which model is on screen right now, and does
it still correspond to the script plus the latest acceptance?  Four situations
must stay visibly distinct: the script was edited, the last run failed, a
checkpoint was restored, and the model was accepted.  The function is pure so
the transitions can be tested without Qt.
"""
from __future__ import annotations

from typing import Any

from .delivery_status import build_delivery_status

STATE_LABELS = {
    "never_run": "尚未运行",
    "script_modified": "脚本已修改",
    "run_failed": "运行失败",
    "checkpoint_restored": "检查点恢复",
    "accepted": "模型已验收",
    "current": "与脚本一致",
}


def _short(revision: Any) -> str:
    text = str(revision or "")
    return text[:8] if text else "-"


def _status(
    state: str,
    label: str,
    tone: str,
    detail: str,
    version: dict[str, Any],
    **extra: Any,
) -> dict[str, Any]:
    return {
        "state": state,
        "label": label,
        "tone": tone,
        "detail": detail,
        "script_revision": str(version.get("script_revision") or ""),
        "model_revision": str(version.get("model_revision") or ""),
        "model_current": bool(version.get("model_current")),
        "version_verified": bool(version.get("version_verified")),
        "successful_runs": int(version.get("successful_runs") or 0),
        **extra,
    }


def build_model_status(
    version: dict[str, Any] | None,
    last_error: dict[str, Any] | None = None,
    restored: dict[str, Any] | None = None,
    accepted: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derives the persistent model state from host evidence."""
    data = version if isinstance(version, dict) else {}
    script = str(data.get("script_revision") or "")
    model = str(data.get("model_revision") or "")
    verified = bool(data.get("version_verified"))
    current = bool(data.get("model_current"))
    error_revision = str((last_error or {}).get("revision") or "")
    error_current = bool(error_revision and error_revision == script)
    restore_active = bool(
        restored
        and restored.get("revision")
        and str(restored["revision"]) == script
    )
    accepted_state = accepted if isinstance(accepted, dict) else {}
    accepted_ok = bool(accepted_state.get("accepted", True))
    accepted_current = bool(
        accepted_ok
        and model
        and current
        and str(accepted_state.get("revision") or "") == model
    )
    extras = {
        "restored": restore_active,
        "accepted": accepted_current,
        "checkpoint_id": str((restored or {}).get("checkpoint_id") or ""),
        "accepted_summary": str(accepted_state.get("summary") or ""),
        "last_error": str((last_error or {}).get("message") or ""),
        "last_error_revision": error_revision,
    }
    extras["delivery"] = build_delivery_status(data, accepted_state, last_error)

    if not verified:
        if restore_active:
            return _status(
                "checkpoint_restored",
                "检查点恢复 · 未渲染",
                "warning",
                "已恢复检查点 {}（revision {}），但还没有成功渲染的模型。".format(
                    extras["checkpoint_id"] or "(未知)", _short(script)
                ),
                data,
                **extras,
            )
        return _status(
            "never_run",
            STATE_LABELS["never_run"],
            "neutral",
            "还没有成功渲染的模型；画布可能为空或来自导入。",
            data,
            **extras,
        )

    if error_current:
        message = extras["last_error"] or "脚本运行失败。"
        if restore_active:
            return _status(
                "checkpoint_restored",
                "检查点恢复 · 重跑失败",
                "error",
                "已恢复检查点 {}，但 rerun 失败：{}；画布仍是 revision {}。".format(
                    extras["checkpoint_id"] or "(未知)", message, _short(model)
                ),
                data,
                **extras,
            )
        return _status(
            "run_failed",
            STATE_LABELS["run_failed"],
            "error",
            "脚本 revision {} 运行失败：{}；画布仍是 revision {}。".format(
                _short(script), message, _short(model)
            ),
            data,
            **extras,
        )

    if not current:
        if restore_active:
            return _status(
                "checkpoint_restored",
                "检查点恢复 · 未重跑",
                "warning",
                "已恢复检查点 {}，脚本 revision {} 尚未运行；画布仍是 revision {}。".format(
                    extras["checkpoint_id"] or "(未知)", _short(script), _short(model)
                ),
                data,
                **extras,
            )
        detail = "当前脚本 revision {} 尚未运行；画布显示 revision {}（第 {} 次成功运行）。".format(
            _short(script), _short(model), int(data.get("successful_runs") or 0)
        )
        if error_revision:
            detail += " 最近一次运行失败于 revision {}。".format(
                _short(error_revision)
            )
        return _status(
            "script_modified",
            STATE_LABELS["script_modified"],
            "warning",
            detail,
            data,
            **extras,
        )

    if restore_active:
        rerun_ok = (restored or {}).get("rerun_ok")
        if rerun_ok is False:
            label = "检查点恢复 · 重跑失败"
            tone = "error"
        elif rerun_ok is True:
            label = "检查点恢复 · 已重跑"
            tone = "ok"
        else:
            label = "检查点恢复 · 未重跑"
            tone = "warning"
        return _status(
            "checkpoint_restored",
            label,
            tone,
            "当前画布来自检查点 {}（revision {}）。".format(
                extras["checkpoint_id"] or "(未知)", _short(model)
            ),
            data,
            **extras,
        )

    if accepted_current:
        detail = "当前模型 revision {} 已通过验收检查。".format(_short(model))
        if extras["accepted_summary"]:
            detail += " 验收摘要：" + extras["accepted_summary"]
        return _status(
            "accepted",
            STATE_LABELS["accepted"],
            "ok",
            detail,
            data,
            **extras,
        )

    return _status(
        "current",
        STATE_LABELS["current"],
        "ok",
        "画布与当前脚本一致（revision {}，第 {} 次成功运行）。".format(
            _short(model), int(data.get("successful_runs") or 0)
        ),
        data,
        **extras,
    )


def status_tooltip(status: dict[str, Any] | None) -> str:
    data = status if isinstance(status, dict) else {}
    lines = [
        "模型状态：{}".format(data.get("label") or "未知"),
        str(data.get("detail") or ""),
        "脚本版本：{}".format(_short(data.get("script_revision"))),
        "画布版本：{}".format(_short(data.get("model_revision"))),
        "成功运行：{} 次".format(int(data.get("successful_runs") or 0)),
    ]
    if data.get("last_error"):
        lines.append("最近错误：{}".format(data["last_error"]))
    if data.get("accepted_summary"):
        lines.append("验收摘要：{}".format(data["accepted_summary"]))
    return "\n".join(line for line in lines if line)


__all__ = ["STATE_LABELS", "build_model_status", "status_tooltip"]