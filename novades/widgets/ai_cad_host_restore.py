# -*- coding: utf-8 -*-
"""Restore outcome shaping for the checkpoint host.

Split from :mod:`ai_cad_host_checkpoints` to keep that module under the line
limit.  The decision is UI-free so it can be tested with plain dictionaries.
"""
from __future__ import annotations

from typing import Any


def restore_outcome(
    version: dict[str, Any], run: dict[str, Any] | None
) -> dict[str, Any]:
    """Decides ``ok``/``model_stale``/``hint`` for a restore.

    ``run`` is the nested ``run_code`` result when a rerun was attempted.
    A cancelled rerun is reported as such instead of being called a script
    failure, and a stale preview always carries a next-step hint.
    """
    rerun_ok = bool(run is not None and run.get("ok"))
    cancelled = bool(run is not None and run.get("cancelled"))
    stale = (
        bool(version.get("version_verified"))
        and not version.get("model_current")
        and not rerun_ok
    )
    if cancelled:
        hint = "run_current_script"
        message = (
            "检查点已恢复，但重新运行被停止，画布仍属于旧版本；"
            "请重新运行当前脚本。"
        )
    elif run is not None and not rerun_ok:
        hint = "fix_script_then_run"
        message = (
            "检查点已恢复，但重新运行失败，画布仍属于旧版本；"
            "请修复脚本后再运行。"
        )
    else:
        hint = "run_current_script"
        message = (
            "检查点已恢复，但当前画布仍属于旧版本（未重新运行）；"
            "请运行当前脚本后再检查或导出。"
        )
    outcome: dict[str, Any] = {
        "ok": not (run is not None and not rerun_ok),
        "rerun_ok": rerun_ok if run is not None else None,
        "model_stale": stale,
    }
    if run is not None and not rerun_ok:
        outcome["error"] = "cancelled" if cancelled else "rerun_failed"
        outcome["restored"] = True
    if stale:
        outcome["hint"] = hint
        outcome["message"] = message
        outcome["restored"] = True
    return outcome


__all__ = ["restore_outcome"]