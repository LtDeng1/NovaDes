# -*- coding: utf-8 -*-
"""Worker-thread tool bridge for :class:`AgentRuntime`.

Split out of ``runtime`` so both files stay under the line limit.  The mixin
assumes ``_dispatcher``, ``_cancel``, ``_shutdown`` and ``_session`` exist.
"""
from __future__ import annotations

import json
from typing import Any

from .contracts import ToolCall, ToolResult, new_id
from .revisions import revision_from_result
from .tool_runner import CANCELLED_REASON


class ToolBridgeMixin:
    # ------------------------------------------------------------------
    # Tool / context bridges
    # ------------------------------------------------------------------
    def _execute_tool(self, call: ToolCall) -> ToolResult:
        # The cancel check and the dispatch are not atomic: the user can press
        # stop between the loop's check and this call.  Never start a tool for
        # a run that has already been stopped.
        if self._cancel.is_set() or self._shutdown.is_set():
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content=CANCELLED_REASON,
                is_error=True,
                cancelled=True,
            )
        if self._dispatcher is None:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="没有可用的 CAD 工具调度器。",
                is_error=True,
            )
        result = self._dispatcher.dispatch(call)
        if not isinstance(result, ToolResult):
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具调度器返回了无效结果。",
                is_error=True,
            )
        self._note_revision(result)
        return result

    def _note_revision(self, result: ToolResult) -> None:
        revision = revision_from_result(result.content, result.is_error)
        if revision:
            self._session.last_seen_revision = revision

    def _read_context(self, note: bool = True) -> dict[str, Any]:
        if self._dispatcher is None:
            return {}
        call = ToolCall(id=new_id("ctx"), name="get_workspace_state", arguments={})
        try:
            result = self._dispatcher.dispatch(call)
        except Exception:  # noqa: BLE001 - context is best-effort
            return {}
        if result.is_error:
            return {}
        if note:
            self._note_revision(result)
        try:
            data = json.loads(result.content)
        except (TypeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}