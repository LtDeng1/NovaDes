# -*- coding: utf-8 -*-
"""Submission-time identity for one agent task.

A prompt belongs to the workspace, session and document that were open when
the user sent it.  ZCode's ``CommandInbox`` pins the same envelope so a
command can never mutate a different document after a switch.  NovaDes stores
the identity on the queue item, persists it with the session, and refuses to
run the item when the live editor no longer matches.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .contracts import new_id
from .storage import same_document, workspace_key


@dataclass(frozen=True)
class TaskIdentity:
    """The immutable envelope captured before a prompt is queued."""

    command_id: str
    session_id: str = ""
    workspace_id: str = ""
    document_id: str = ""
    # Script revision the user saw at submission time.  A different revision
    # at execution time does not block the task (the user may have edited the
    # script while it waited), but the model is told to re-read before writing.
    revision: str = ""
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "command_id": self.command_id,
            "session_id": self.session_id,
            "workspace_id": self.workspace_id,
            "document_id": self.document_id,
            "revision": self.revision,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> "TaskIdentity | None":
        if not isinstance(payload, dict):
            return None
        command_id = str(payload.get("command_id") or "")
        if not command_id:
            return None
        try:
            created_at = float(payload.get("created_at") or time.time())
        except (TypeError, ValueError):
            created_at = time.time()
        return cls(
            command_id=command_id,
            session_id=str(payload.get("session_id") or ""),
            workspace_id=str(payload.get("workspace_id") or ""),
            document_id=str(payload.get("document_id") or ""),
            revision=str(payload.get("revision") or ""),
            created_at=created_at,
        )

    # ------------------------------------------------------------------
    # Admission checks
    # ------------------------------------------------------------------
    def workspace_matches(self, workspace: str) -> bool:
        """An empty side means "unknown"; only two known values are compared."""
        if not self.workspace_id or not workspace:
            return True
        return workspace_key(self.workspace_id) == workspace_key(workspace)

    def document_matches(self, document: str) -> bool:
        if not self.document_id or not document:
            return True
        return same_document(self.document_id, document)

    def mismatch(
        self, session_id: str = "", workspace: str = "", document: str = ""
    ) -> str:
        """Returns a user-facing reason, or empty when the task may run."""
        if self.session_id and session_id and self.session_id != session_id:
            return "任务提交后已切换会话。"
        if not self.workspace_matches(workspace):
            return "任务提交后工作区已切换。"
        if not self.document_matches(document):
            return "任务提交后编辑器已切换到其他文档。"
        return ""

    def revision_mismatch(
        self, current_revision: str
    ) -> dict[str, str] | None:
        current = str(current_revision or "")
        if not self.revision or not current or current == self.revision:
            return None
        return {"submitted": self.revision, "current": current}


def submission_identity(session: Any, host: Any) -> TaskIdentity:
    """Snapshots the live editor before the prompt enters the queue.

    The host owns the authoritative workspace/document/revision.  If it cannot
    report them (headless tests, no editor), the session's pinned values are
    used and the revision stays empty (meaning "not checked").
    """
    snapshot: dict[str, Any] = {}
    getter = getattr(host, "submission_snapshot", None)
    if callable(getter):
        try:
            snapshot = dict(getter() or {})
        except Exception:  # noqa: BLE001 - submission must still work
            snapshot = {}
    return TaskIdentity(
        command_id=new_id("cmd"),
        session_id=str(getattr(session, "session_id", "") or ""),
        workspace_id=str(
            snapshot.get("workspace_id")
            or getattr(session, "workspace", "")
            or ""
        ),
        document_id=str(
            snapshot.get("document_id")
            or getattr(session, "target_document", "")
            or ""
        ),
        revision=str(snapshot.get("revision") or ""),
    )


__all__ = ["TaskIdentity", "submission_identity"]