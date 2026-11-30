# -*- coding: utf-8 -*-
"""Per-attempt records and repair feedback for the closed-loop eval."""
from __future__ import annotations

from typing import Any


def failure_feedback(evaluation: dict[str, Any]) -> str:
    acceptance = evaluation.get("acceptance") or {}
    failures = [str(item) for item in acceptance.get("failures") or []]
    clearance = [
        "{} 间隙不满足".format("/".join(item.get("objects") or []))
        for item in evaluation.get("clearances") or []
        if not item.get("passed")
    ]
    deep = evaluation.get("deep") or {}
    summary = deep.get("summary") or {}
    if summary.get("unsound"):
        failures.append("布尔检查不通过：{}".format("、".join(summary["unsound"])))
    if summary.get("topology_error_count"):
        failures.append("拓扑错误 {} 个".format(summary["topology_error_count"]))
    if evaluation.get("version_ok") is False:
        failures.append("模型几何与当前脚本版本不一致")
    details = "；".join(failures + clearance + [str(evaluation.get("error") or "")])
    return (
        "独立验收未通过：{}。请直接修改当前模型脚本并重新运行，修复后完成几何与"
        "尺寸验收；不要只解释，也不要声称已完成。"
    ).format(details.strip("；") or "未通过")


def attempt_record(
    index: int,
    kind: str,
    user_text: str,
    turn: dict[str, Any],
    session: Any,
    host: Any,
    checks: list[dict[str, Any]],
    clearances: list[dict[str, Any]],
    deep: bool,
    snapshot: bool,
) -> dict[str, Any]:
    evaluation = host.measure(checks, clearances, deep=deep)
    shot = ""
    if snapshot and host.items:
        captured = host.capture_viewport(
            "eval_attempt_{}.png".format(index), camera="iso", fit=True
        )
        if captured.get("ok"):
            shot = str(captured.get("absolute_path") or "")
    return {
        "index": index,
        "kind": kind,
        "user_text": user_text,
        "status": turn["result"].get("status"),
        "result": turn["result"],
        "completion": turn["result"].get("completion"),
        "cancelled": turn["result"].get("status") == "cancelled",
        "cancel_triggered": turn["cancel_triggered"],
        "tool_steps": turn["tool_steps"],
        "tool_names": turn["tool_names"],
        "tokens": turn["tokens"],
        "usage": turn["usage"],
        "duration_ms": turn["duration_ms"],
        "trace": turn["trace"],
        "events": turn["events"],
        "messages": [message.to_dict() for message in session.messages],
        "evaluation": evaluation,
        "script": host.code,
        "runtime_error": host.error,
        "model_version": host.model_version(),
        "last_run": host.last_run,
        "screenshot": shot,
    }


__all__ = ["attempt_record", "failure_feedback"]