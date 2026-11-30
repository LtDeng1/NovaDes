# -*- coding: utf-8 -*-
"""Task record: title, status, script and the bound agent session."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

DRAFT_TITLE = "未命名任务"
STATUS_DRAFT = "草稿"
STATUS_ACTIVE = "进行中"
STATUS_DONE = "已完成"
STATUS_INCOMPLETE = "未完成"
STATUS_FAILED = "失败"


def default_task_code(title=DRAFT_TITLE):
    """A new task starts with an empty script; the agent fills it in."""
    return ""


# The sample cube shipped in earlier drafts.  ``start_new_task`` clears it
# when reusing such a draft, so upgrading does not keep showing a fake model.
_LEGACY_STARTER_LINES = (
    "from build123d import *",
    "with BuildPart() as part:",
    "Box(20, 20, 20)",
    "show_object(part)",
)


def is_legacy_starter_code(code):
    """Returns True for the old sample-cube starter script."""
    lines = [line.strip() for line in str(code or "").splitlines() if line.strip()]
    if len(lines) != 5 or not lines[0].startswith("# "):
        return False
    return tuple(lines[1:]) == _LEGACY_STARTER_LINES


def new_task_id():
    return "task_{}".format(uuid.uuid4().hex[:12])


@dataclass
class TaskRecord:
    """One row in the sidebar list plus its persisted state.

    ``draft`` marks the ZCode-style empty task: it is reused by every
    "new task" click and only becomes a real task after the first message.
    """

    task_id: str = field(default_factory=new_task_id)
    title: str = DRAFT_TITLE
    status: str = STATUS_DRAFT
    code: str = field(default_factory=default_task_code)
    project: str = ""
    workspace_id: str = ""
    session_id: str = ""
    draft: bool = False
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def touch(self):
        self.updated_at = time.time()

    def to_dict(self):
        return {
            "task_id": self.task_id,
            "title": self.title,
            "status": self.status,
            "code": self.code,
            "project": self.project,
            "workspace_id": self.workspace_id,
            "session_id": self.session_id,
            "draft": self.draft,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: Any):
        if not isinstance(payload, dict) or not payload.get("task_id"):
            return None
        return cls(
            task_id=str(payload["task_id"]),
            title=str(payload.get("title") or DRAFT_TITLE),
            status=str(payload.get("status") or STATUS_DRAFT),
            code=str(payload.get("code") or default_task_code()),
            project=str(payload.get("project") or ""),
            workspace_id=str(payload.get("workspace_id") or ""),
            session_id=str(payload.get("session_id") or ""),
            draft=bool(payload.get("draft")),
            created_at=float(payload.get("created_at") or time.time()),
            updated_at=float(payload.get("updated_at") or time.time()),
        )
