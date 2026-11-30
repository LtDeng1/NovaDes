# -*- coding: utf-8 -*-
"""JSON persistence for automations (``~/.novades/automations.json``).

Same atomic-write pattern as the task and project stores, so a crash mid-save
cannot leave a half-written file behind.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .model import AutomationRecord

LOG = logging.getLogger(__name__)


def default_automations_path():
    override = os.environ.get("NOVADES_AUTOMATIONS_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".novades" / "automations.json"


class AutomationStore:
    def __init__(self, path=None):
        self.path = Path(path).expanduser() if path else default_automations_path()
        self.automations = []
        self.is_new = not self.path.is_file()
        self.load()

    # ------------------------------------------------------------------
    def load(self):
        if not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            LOG.warning("Failed to load automations: %s", exc)
            self.is_new = True
            return
        if not isinstance(payload, dict):
            LOG.warning("Failed to load automations: unexpected payload")
            self.is_new = True
            return
        records = []
        for item in payload.get("automations") or []:
            record = AutomationRecord.from_dict(item)
            if record is not None:
                records.append(record)
        self.automations = records

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "automations": [record.to_dict() for record in self.automations],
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
            LOG.warning("Failed to save automations: %s", exc)
            return False

    # ------------------------------------------------------------------
    def get(self, automation_id):
        if not automation_id:
            return None
        return next(
            (r for r in self.automations if r.automation_id == automation_id), None
        )

    def create(self, title, prompt, schedule, workspace_id="", workspace_name=""):
        record = AutomationRecord(
            title=title,
            prompt=prompt,
            schedule=schedule,
            workspace_id=workspace_id,
            workspace_name=workspace_name,
        )
        record.touch()
        self.automations.insert(0, record)
        self.save()
        return record

    def remove(self, automation_id):
        record = self.get(automation_id)
        if record is None:
            return False
        self.automations.remove(record)
        self.save()
        return True

    def save_record(self, record):
        record.touch()
        return self.save()
