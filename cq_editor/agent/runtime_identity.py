# -*- coding: utf-8 -*-
"""Submission identity and queue persistence for :class:`AgentRuntime`.

Split out of ``runtime`` so the worker stays readable.  The mixin owns the
persisted waiting list and the pre-run check that refuses to execute an item
against a different session, workspace or document.
"""
from __future__ import annotations

from typing import Any

from .contracts import new_id
from .prompt_queue import PAUSE_IDENTITY, PAUSE_RESTORED, QueueItem
from .task_identity import TaskIdentity


class TaskIdentityMixin:
    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _persist_queue(self) -> None:
        items = [item.to_dict() for item in self._queue.snapshot()]
        self._session.set_pending_tasks(items)

    def _restore_queue(self) -> int:
        pending = getattr(self._session, "pending_tasks", None) or []
        count = self._queue.restore(pending)
        if count:
            # Recovered tasks are never auto-run: the editor may have moved on
            # while the application was closed.  The user reviews and resumes.
            self._queue.pause(PAUSE_RESTORED)
            self._emit_queue()
        return count

    def _default_identity(self) -> TaskIdentity:
        session = self._session
        return TaskIdentity(
            command_id=new_id("cmd"),
            session_id=str(getattr(session, "session_id", "") or ""),
            workspace_id=str(getattr(session, "workspace", "") or ""),
            document_id=str(getattr(session, "target_document", "") or ""),
        )

    # ------------------------------------------------------------------
    # Admission
    # ------------------------------------------------------------------
    def _identity_mismatch(
        self, identity: TaskIdentity, session: Any, live: dict[str, Any]
    ) -> str:
        return identity.mismatch(
            session_id=str(getattr(session, "session_id", "") or ""),
            workspace=str(live.get("workspace_root") or ""),
            document=str(
                live.get("document_id") or live.get("document_path") or ""
            ),
        )

    def _accept_task(self, item: QueueItem) -> bool:
        """Refuses to run a queued prompt against a different context.

        The item was submitted in document A.  If the editor now shows B (or
        the workspace/session changed), running it would let a stale task
        mutate the wrong document.  Put it back at the front and pause the
        queue; the user can switch back and press 「继续」.
        """
        identity = item.identity
        if identity is None:
            return True
        with self._lock:
            session = self._session
        # The read must not update the session's read revision: the live
        # editor may belong to another document at this point.
        live = self._read_context(note=False)
        reason = self._identity_mismatch(identity, session, live)
        if not reason:
            return True
        self._queue.requeue(item)
        self._queue.pause(PAUSE_IDENTITY)
        detail = "排队任务未执行：{}".format(reason)
        detail += "目标文档：{}。".format(identity.document_id or "未知")
        current = str(live.get("document_id") or live.get("document_path") or "")
        if current:
            detail += "当前文档：{}。".format(current)
        detail += "切回目标文档后点击「继续」，或移除该任务。"
        self._sink().status("queue", "warning", detail)
        self._emit_queue()
        return False


__all__ = ["TaskIdentityMixin"]