# -*- coding: utf-8 -*-
"""Presenter views: history replay, approval dialogs and tool headlines.

Split from ``ai_agent_presenter`` so both modules stay under 300 lines.  These
are plain functions taking the presenter; they keep the Qt dialog handling and
the replay rules out of the event dispatcher.
"""

from __future__ import annotations

import logging

from PySide6.QtWidgets import QDialog

from ..agent.contracts import Role
from ..agent.plan import PlanStep
from .ai_approval_dialog import ApprovalDialog

LOG = logging.getLogger(__name__)


def plan_steps(payload) -> list[PlanStep]:
    """Rebuilds plan steps from an event payload (never raises)."""
    steps = []
    for item in payload or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        status = str(item.get("status") or "pending")
        steps.append(
            PlanStep(
                id=str(item.get("id") or title),
                title=title,
                status=status if status in ("pending", "in_progress", "completed") else "pending",
            )
        )
    return steps


def render_history(presenter) -> None:
    """Replays the session into the chat view, newest last."""
    chat = presenter.panel.chat_view
    chat.clear_messages()
    session = presenter.controller.session
    presenter.panel.set_plan(session.plan, running=False)
    presenter.panel.set_queue(
        presenter.controller.queue_items(),
        presenter.controller.queue_paused is False,
        presenter.controller.queue_pause_reason,
    )
    for message in session.messages[-80:]:
        if message.meta.get("hidden"):
            continue  # completion-contract nudges are model-only
        if message.role == Role.USER.value:
            text = str(message.meta.get("display") or message.content)
            if text.strip():
                chat.append_message(text, True, created_at=message.created_at)
        elif message.role == Role.ASSISTANT.value and message.content.strip():
            reasoning = str(message.meta.get("reasoning") or "").strip()
            if reasoning:
                row = chat.begin_reasoning()
                row.append_text(reasoning)
                row.finish()
            chat.append_message(
                message.content, False, created_at=message.created_at
            )
        elif message.role == Role.TOOL.value:
            state = "error" if message.meta.get("is_error") else "done"
            chat.append_tool_event(
                message.tool_call_id or message.message_id,
                message.name or "tool",
                state,
                content=message.content,
            )


def handle_approval(presenter, data: dict) -> None:
    """Shows the diff dialog and always answers the waiting worker."""
    request_id = data.get("request_id")
    if not request_id:
        return
    current_code = ""
    execution_note = ""
    try:
        host = presenter.controller.host
        current_code = host.get_code().get("code") or ""
        call = data.get("call") or {}
        if call.get("name") in {"run_current_script", "write_and_run", "restore_checkpoint"}:
            from pathlib import Path
            from ..agent.sandbox import approval_status

            workspace = call.get("workspace_id") or host.workspace_root()
            document = call.get("target_document") or host.current_document()
            script_dir = str(Path(document).parent) if document and document != "__untitled__" else workspace
            execution_note = "工作区 {}\n脚本目录 {}\n{}".format(
                workspace, script_dir, approval_status(host.effective_script_sandbox())
            )
    except Exception:  # noqa: BLE001 - the dialog still works without code
        pass
    approved = False
    try:
        dialog = ApprovalDialog(presenter.panel, data, current_code)
        if execution_note:
            dialog.set_execution_note(execution_note)
        if data.get("expires_at") is not None:
            import time
            from PySide6.QtCore import QTimer

            timer = QTimer(dialog)
            timer.setSingleShot(True)
            timer.timeout.connect(dialog.reject)
            timer.start(int(max(0.0, data["expires_at"] - time.monotonic()) * 1000))
        presenter._approval_dialog = dialog
        approved = dialog.exec() == QDialog.Accepted and dialog.approved
    except Exception:  # noqa: BLE001 - never leave the worker waiting
        LOG.exception("Approval dialog failed")
        approved = False
    finally:
        presenter._approval_dialog = None
    presenter.controller.resolve_approval(str(request_id), approved)
    presenter.panel.set_status(
        "busy", "已允许，执行中…" if approved else "已拒绝该操作"
    )


def call_headline(call: dict) -> str:
    """Returns the detail after the tool label (the row adds the label)."""
    name = call.get("name") or "unknown"
    arguments = call.get("arguments") or {}
    if not isinstance(arguments, dict):
        return ""
    if name in ("write_code", "write_and_run"):
        code = str(arguments.get("code") or "")
        lines = code.count("\n") + 1 if code else 0
        summary = str(arguments.get("summary") or "").strip()[:60]
        detail = "{} 行".format(lines) if lines else ""
        if summary:
            detail = "{} · {}".format(detail, summary) if detail else summary
        return detail
    if name == "export_model":
        return "{} → {}".format(
            str(arguments.get("format") or "?").upper(),
            arguments.get("path") or "默认路径",
        )
    if name in (
        "read_file",
        "write_text_file",
        "edit_text_file",
        "list_files",
        "search_text",
    ):
        return str(arguments.get("path") or "")
    if name == "read_artifact":
        detail = str(arguments.get("artifact_id") or "")
        if arguments.get("offset"):
            detail += " @{}".format(arguments["offset"])
        return detail
    return ""
