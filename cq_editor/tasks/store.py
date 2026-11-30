# -*- coding: utf-8 -*-
"""JSON persistence for tasks (``~/.novades/tasks.json``).

The file holds every task record plus the last active id, so a restart
reopens the task and its bound agent session instead of the sample list.
Writes are atomic, mirroring :class:`~cq_editor.agent.storage.SessionStore`.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .model import STATUS_ACTIVE, STATUS_DONE, STATUS_DRAFT, TaskRecord, default_task_code

LOG = logging.getLogger(__name__)


def default_tasks_path():
    override = os.environ.get("NOVADES_TASKS_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".novades" / "tasks.json"


class TaskStore:
    def __init__(self, path=None):
        self.path = Path(path).expanduser() if path else default_tasks_path()
        self.tasks = []
        self.last_active_id = None
        self.is_new = not self.path.is_file()
        self.load()

    # ------------------------------------------------------------------
    # Disk
    # ------------------------------------------------------------------
    def load(self):
        if not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            LOG.warning("Failed to load tasks: %s", exc)
            # A corrupt file should not leave the sidebar permanently empty.
            self.is_new = True
            return
        if not isinstance(payload, dict):
            LOG.warning("Failed to load tasks: unexpected payload")
            self.is_new = True
            return
        records = []
        for item in payload.get("tasks") or []:
            record = TaskRecord.from_dict(item)
            if record is not None:
                records.append(record)
        self.tasks = records
        self.last_active_id = payload.get("last_active_id") or None
        self._settle_stale_runs()

    def _settle_stale_runs(self):
        """No run survives a restart, so "进行中" would spin forever."""
        changed = False
        for record in self.tasks:
            if record.status == STATUS_ACTIVE:
                record.status = STATUS_DRAFT if record.draft else STATUS_DONE
                changed = True
        if changed:
            self.save()

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "last_active_id": self.last_active_id,
                "tasks": [record.to_dict() for record in self.tasks],
            }
            temp = self.path.with_suffix(self.path.suffix + ".tmp")
            temp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temp, self.path)
            try:
                self.path.chmod(0o600)
            except OSError:
                pass
            self.is_new = False
            return True
        except OSError as exc:
            LOG.warning("Failed to save tasks: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Records
    # ------------------------------------------------------------------
    def get(self, task_id):
        if not task_id:
            return None
        return next((r for r in self.tasks if r.task_id == task_id), None)

    def create(self, title, status=STATUS_DRAFT, code=None, project="", draft=False,
               workspace_id=""):
        record = TaskRecord(
            title=title,
            status=status,
            code=code or default_task_code(title),
            project=project,
            workspace_id=workspace_id,
            draft=draft,
        )
        self.tasks.insert(0, record)
        self.save()
        return record

    def update(self, task_id, **fields):
        record = self.get(task_id)
        if record is None:
            return None
        for name, value in fields.items():
            if hasattr(record, name):
                setattr(record, name, value)
        record.touch()
        self.save()
        return record

    def remove(self, task_id):
        record = self.get(task_id)
        if record is None:
            return False
        self.tasks.remove(record)
        if self.last_active_id == task_id:
            self.last_active_id = None
        self.save()
        return True

    def draft(self):
        """The single reusable empty task, if one is still unsent."""
        return next((r for r in self.tasks if r.draft), None)

    def set_last_active(self, task_id):
        self.last_active_id = task_id
        self.save()

    def last_active(self):
        return self.get(self.last_active_id)
