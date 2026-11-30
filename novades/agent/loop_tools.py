# -*- coding: utf-8 -*-
"""Tool-batch execution for :class:`AgentLoop`.

Split from ``loop`` to keep both files under the line limit.  The mixin owns
the ordering guarantees: every declared call is settled before a terminal
return, and a detected repeat stops the remaining calls instead of executing
them with identical arguments.
"""
from __future__ import annotations

from typing import Any

from .events import EventType
from .run_budget import REASON_TIME, pause_run
from .session import AgentSession
from .tool_images import publish_tool_images
from .tool_runner import (
    INTERRUPTED_REASON,
    REPEATED_REASON,
    settle_unexecuted,
)


class ToolBatchMixin:
    def _run_tool_batch(
        self,
        calls: list[Any],
        session: AgentSession,
        messages: list[dict[str, Any]],
        run_id: str,
        repeat_guard: Any,
    ) -> dict[str, Any] | None:
        """Runs one assistant tool batch; returns a terminal result or None."""
        images: list[str] = []
        for index, call in enumerate(calls):
            if self._cancelled():
                settle_unexecuted(
                    calls[index:], session, run_id, self.registry, self.sink
                )
                return self._cancel(session, run_id)
            budget_reason = self.budget.check()
            if budget_reason == REASON_TIME:
                settle_unexecuted(
                    calls[index:], session, run_id, self.registry, self.sink,
                    "任务达到时间上限，工具未执行。",
                )
                return pause_run(self, session, run_id, budget_reason)
            try:
                result = self._handle_call(session, messages, run_id, call)
            except Exception:
                # The assistant message already entered history.  Leaving this
                # call and its siblings without results would poison the next
                # request, so settle them as "result unknown".
                settle_unexecuted(
                    calls[index:],
                    session,
                    run_id,
                    self.registry,
                    self.sink,
                    INTERRUPTED_REASON,
                )
                raise
            if result is None:
                # The call started but returned no result; settle it as
                # "unknown" too, or the batch would stay incomplete.
                settle_unexecuted(
                    calls[index:],
                    session,
                    run_id,
                    self.registry,
                    self.sink,
                    INTERRUPTED_REASON,
                )
                return self._cancel(session, run_id)
            self._observe_completion(call.name, result)
            images.extend(getattr(result, "images", None) or [])

            tool = self.registry.get(call.name)
            verdict = repeat_guard.observe(
                call, result, tool.spec.risk if tool is not None else None
            )
            if verdict.warn:
                self.sink.emit(
                    EventType.DUPLICATE_CALL_DETECTED,
                    run_id,
                    call_id=call.id,
                    tool=call.name,
                    count=verdict.count,
                    message=verdict.message,
                    stopped=verdict.stop,
                )
            if verdict.stop:
                # The failing call has its result; settle the rest of the
                # batch so history stays valid before reporting failure.
                settle_unexecuted(
                    calls[index + 1 :],
                    session,
                    run_id,
                    self.registry,
                    self.sink,
                    REPEATED_REASON,
                )
                return self._fail(run_id, verdict.message)
        publish_tool_images(session, images)
        return None
