# -*- coding: utf-8 -*-
"""Event projection from :class:`AgentController` to the Qt chat panel.

Split from :mod:`ai_agent_presenter` to keep both modules under the line limit.
The presenter owns commands/history; this mixin owns the event stream.
"""
from __future__ import annotations

import json

from ..agent.events import EventType
from . import ai_presenter_views as views
from .ai_chat_widgets import TOOL_LABELS


class PresenterEventMixin:
    def _on_event(self, event) -> None:
        if self._shutdown:
            return
        kind = event.type
        data = event.data or {}
        chat = self.panel.chat_view

        if kind == EventType.RUN_STARTED:
            chat.end_assistant()
            text = str(data.get("text") or "")
            if text.strip():
                chat.append_message(text, True)
            self.panel.set_busy(True)
            self.panel.set_status("busy", "思考中…")
            self.panel.begin_working()
            # A plan left over from an earlier run resumes spinning: the new
            # run continues the same task outline until the model replaces it.
            self.panel.set_plan(self.controller.session.plan, running=True)
            self._emit_run_state("running")
        elif kind == EventType.PLAN_UPDATED:
            self.panel.set_plan(views.plan_steps(data.get("plan")), running=True)
        elif kind == EventType.QUEUE_UPDATED:
            self.panel.set_queue(
                data.get("items") or [],
                data.get("auto_drain", True),
                data.get("pause_reason") or "",
            )
        elif kind == EventType.REASONING_STARTED:
            chat.begin_reasoning()
        elif kind == EventType.REASONING_DELTA:
            chat.append_reasoning_delta(data.get("text") or "")
        elif kind == EventType.REASONING_DONE:
            chat.end_reasoning(data.get("text"))
        elif kind == EventType.ASSISTANT_DELTA:
            chat.append_assistant_delta(data.get("text") or "")
        elif kind == EventType.ASSISTANT_MESSAGE:
            message = data.get("message") or {}
            content = message.get("content") or ""
            chat.end_reasoning()
            chat.end_assistant(content if content.strip() else None)
        elif kind == EventType.TOOL_CALL:
            call = data.get("call") or {}
            chat.append_tool_event(
                call.get("id") or "",
                call.get("name") or "unknown",
                "pending",
                headline=self._call_headline(call),
            )
        elif kind == EventType.TOOL_STARTED:
            chat.append_tool_event(
                data.get("call_id") or "", data.get("name") or "", "running"
            )
            self.panel.set_status(
                "busy",
                "执行 {}…".format(
                    TOOL_LABELS.get(data.get("name"), data.get("name") or "工具")
                ),
            )
        elif kind == EventType.TOOL_RESULT:
            content = data.get("content") or data.get("content_preview") or ""
            state = "done"
            if data.get("is_error"):
                state = "denied" if "拒绝" in content else "error"
            chat.append_tool_event(
                data.get("call_id") or "",
                data.get("name") or "",
                state,
                content=content,
            )
            self._maybe_acceptance_summary(data.get("name"), content)
        elif kind == EventType.RETRY_SCHEDULED:
            chat.append_notice(
                "模型请求暂时失败，{} 秒后重试（第 {}/{} 次）。原因：{}".format(
                    round(float(data.get("delay") or 0), 1),
                    data.get("attempt") or 1,
                    data.get("max_retries") or 0,
                    data.get("message") or data.get("error") or "服务暂时不可用",
                ),
                "warning",
            )
            self.panel.set_status("busy", "等待重试…")
        elif kind == EventType.DUPLICATE_CALL_DETECTED:
            chat.append_notice(
                data.get("message") or "检测到重复的无效工具调用。", "warning"
            )
        elif kind == EventType.TOOL_APPROVAL_REQUESTED:
            self._handle_approval(data)
        elif kind == EventType.COMPLETION_INCOMPLETE:
            # The run keeps going; this is the repair instruction the model
            # just received, mirrored to the user as a warning.
            chat.append_notice(
                data.get("message") or "任务尚未完成，正在继续修复。", "warning"
            )
            self.panel.set_status("busy", "未完成，继续修复…")
        elif kind == EventType.RUN_COMPLETED:
            chat.end_reasoning()
            chat.end_assistant()
            self.panel.set_busy(False)
            self.panel.end_working()
            self.panel.set_plan(self.controller.session.plan, running=False)
            self.panel.set_status("ready", "就绪")
            notice = str(data.get("notice") or "").strip()
            if notice:
                # Modification runs show the three verdicts separately instead
                # of collapsing everything into one green "completed".
                chat.append_notice(notice, "success")
            self._emit_run_state("completed")
        elif kind == EventType.RUN_INCOMPLETE:
            chat.end_reasoning()
            chat.end_assistant()
            self.panel.set_busy(False)
            self.panel.end_working()
            self.panel.set_plan(self.controller.session.plan, running=False)
            chat.append_notice(data.get("message") or "任务未完成。", "warning")
            self.panel.set_status("ready", "未完成")
            self._emit_run_state("incomplete")
        elif kind == EventType.RUN_FAILED:
            chat.end_reasoning()
            chat.end_assistant()
            self.panel.set_busy(False)
            self.panel.end_working()
            self.panel.set_plan(self.controller.session.plan, running=False)
            if data.get("paused"):
                chat.append_notice(data.get("error") or "任务已暂停。", "warning")
                self.panel.set_status("ready", "已暂停（可继续）")
                self._emit_run_state("paused")
            else:
                chat.append_notice(data.get("error") or "运行失败。", "error")
                self.panel.set_status("error", "出错了")
                self._emit_run_state("failed")
        elif kind == EventType.RUN_CANCELLED:
            chat.end_reasoning()
            chat.end_assistant()
            self.panel.set_busy(False)
            self.panel.end_working()
            # The plan stays as-is: the steps are still the task's outline and
            # the panel stops spinning because the run is no longer live.
            self.panel.set_plan(self.controller.session.plan, running=False)
            chat.append_notice("已停止当前任务。", "warning")
            self.panel.set_status("ready", "已停止")
            self._emit_run_state("cancelled")
        elif kind == EventType.STATUS:
            raw = data.get("state") or "ready"
            state = "busy" if raw in ("thinking", "tool") else raw
            if state not in ("ready", "busy", "error"):
                state = "ready"
            self.panel.set_status(state, data.get("text") or "")

    def _maybe_acceptance_summary(self, name, content) -> None:
        """Mirrors the task-level acceptance summary into the chat."""
        if name != "check_acceptance":
            return
        try:
            payload = json.loads(content)
        except (TypeError, ValueError):
            return
        if not isinstance(payload, dict):
            return
        summary = payload.get("summary")
        if not isinstance(summary, dict):
            return
        text = str(summary.get("text") or "").strip()
        if not text:
            return
        complete = bool(summary.get("complete"))
        notice = "验收摘要：" + text
        if not complete:
            notice += "。未检查项不等于符合要求。"
        self.panel.chat_view.append_notice(
            notice, "success" if complete else "warning"
        )


__all__ = ["PresenterEventMixin"]
