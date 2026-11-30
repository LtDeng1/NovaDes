# -*- coding: utf-8 -*-
"""Completion-contract half of :class:`AgentLoop`.

The loop no longer treats "the model stopped calling tools" as proof of
completion.  When a run changed the model, this mixin checks the evidence
collected from real tools and either finishes, injects one private repair
instruction, or returns ``incomplete``.  Chat-only and read-only runs skip the
gate entirely.
"""
from __future__ import annotations

from typing import Any

from .completion import (
    MAX_NUDGES,
    CompletionTracker,
    completion_nudge,
    evaluate_completion,
)
from .events import EventType
from .messages import ChatMessage, Role


class CompletionMixin:
    def _init_completion(self) -> None:
        self.completion = CompletionTracker()

    def _observe_completion(self, name: Any, result: Any) -> None:
        tracker = getattr(self, "completion", None)
        if tracker is None:
            tracker = CompletionTracker()
            self.completion = tracker
        tracker.observe(name, result)

    def _complete_or_continue(
        self,
        session: Any,
        run_id: str,
        assistant: Any,
        context: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """Returns a terminal result, or ``None`` to continue repairing."""
        tracker = getattr(self, "completion", None)
        if tracker is None:
            tracker = CompletionTracker()
            self.completion = tracker
        live = self._context()
        report = evaluate_completion(
            tracker,
            live or context or {},
            getattr(session, "design_constraints", {}),
        )
        if report["required"] and not report["ok"] and tracker.nudges < MAX_NUDGES:
            tracker.nudges += 1
            report["nudges"] = tracker.nudges
            nudge = completion_nudge(
                report["generation"], report["geometry"], report["constraints"]
            )
            # Persisted as a hidden user turn: the model sees the contract,
            # while the chat history renderer skips it.
            session.append_message(
                ChatMessage(
                    role=Role.USER.value,
                    content=nudge,
                    meta={"hidden": True, "completion_contract": True},
                )
            )
            self.sink.emit(
                EventType.COMPLETION_INCOMPLETE,
                run_id,
                continuing=True,
                completion=report,
                message=report["message"],
            )
            self.sink.status(run_id, "thinking", "任务未完成，继续修复…")
            return None

        session.clear_interrupted()
        session.clear_budget_stop()
        if report["required"] and not report["ok"]:
            message = report["message"]
            self.sink.emit(
                EventType.RUN_INCOMPLETE,
                run_id,
                message=message,
                completion=report,
                usage=getattr(self, "last_usage", None),
            )
            self.sink.status(run_id, "ready", "未完成")
            return {
                "status": "incomplete",
                "run_id": run_id,
                "message": assistant.content,
                "error": message,
                "completion": report,
            }
        self.sink.emit(
            EventType.RUN_COMPLETED,
            run_id,
            message=assistant.content,
            usage=getattr(self, "last_usage", None),
            completion=report,
            notice=report.get("notice") or "",
        )
        return {
            "status": "completed",
            "run_id": run_id,
            "message": assistant.content,
            "completion": report,
        }


__all__ = ["CompletionMixin"]