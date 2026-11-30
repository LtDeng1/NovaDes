# -*- coding: utf-8 -*-
"""Persistent design tasks shared by the sidebar and the agent session."""

from .model import (
    DRAFT_TITLE,
    STATUS_ACTIVE,
    STATUS_DONE,
    STATUS_DRAFT,
    STATUS_FAILED,
    STATUS_INCOMPLETE,
    TaskRecord,
    default_task_code,
    is_legacy_starter_code,
)
from .store import TaskStore, default_tasks_path
from .titles import title_from_prompt

__all__ = [
    "DRAFT_TITLE",
    "STATUS_ACTIVE",
    "STATUS_DONE",
    "STATUS_DRAFT",
    "STATUS_FAILED",
    "STATUS_INCOMPLETE",
    "TaskRecord",
    "TaskStore",
    "default_task_code",
    "default_tasks_path",
    "is_legacy_starter_code",
    "title_from_prompt",
]
