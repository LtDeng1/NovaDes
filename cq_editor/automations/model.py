# -*- coding: utf-8 -*-
"""Automation records: a prompt, a schedule and its run history.

The model mirrors ZCode's scheduled tasks closely enough to render the same
page: every record has a title, a prompt, a repeat rule, a lifecycle state,
a run counter and the timestamp of its next run.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

KIND_DAILY = "daily"
KIND_WEEKLY = "weekly"
KIND_INTERVAL = "interval"

LIFECYCLE_ACTIVE = "active"
LIFECYCLE_PAUSED = "paused"
LIFECYCLE_COMPLETED = "completed"
LIFECYCLE_FAILED = "failed"

STATUS_LABELS = {
    LIFECYCLE_ACTIVE: "待运行",
    LIFECYCLE_PAUSED: "已暂停",
    LIFECYCLE_COMPLETED: "已完成",
    LIFECYCLE_FAILED: "已失败",
}
RUN_LABELS = {
    "queued": "排队中", "running": "运行中", "completed": "已完成",
    "incomplete": "未完成", "failed": "已失败", "cancelled": "已取消",
    "interrupted": "已中断", "paused": "已暂停",
}
PENDING_RUNS = ("queued", "running")

WEEKDAY_LABELS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def _parse_time(text, default=(9, 0)):
    try:
        hour, minute = str(text).split(":")
        hour, minute = int(hour), int(minute)
    except (TypeError, ValueError):
        return default
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return default
    return hour, minute


def format_time(hour, minute):
    return "{:02d}:{:02d}".format(int(hour), int(minute))


@dataclass
class Schedule:
    """A repeat rule: every day, on chosen weekdays, or every N minutes."""

    kind: str = KIND_DAILY
    time: str = "09:00"
    weekdays: list = field(default_factory=lambda: [0])
    minutes: int = 60

    # ------------------------------------------------------------------
    def to_dict(self):
        return {
            "kind": self.kind,
            "time": self.time,
            "weekdays": list(self.weekdays),
            "minutes": int(self.minutes),
        }

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict):
            return cls()
        kind = str(payload.get("kind") or KIND_DAILY)
        if kind not in (KIND_DAILY, KIND_WEEKLY, KIND_INTERVAL):
            kind = KIND_DAILY
        weekdays = [int(day) for day in payload.get("weekdays") or [] if 0 <= int(day) <= 6]
        return cls(
            kind=kind,
            time=str(payload.get("time") or "09:00"),
            weekdays=weekdays or [0],
            minutes=max(1, int(payload.get("minutes") or 60)),
        )

    # ------------------------------------------------------------------
    def describe(self):
        """Human summary used on cards, e.g. ``每天 09:00``."""
        if self.kind == KIND_INTERVAL:
            return "每 {} 分钟".format(int(self.minutes))
        hour, minute = _parse_time(self.time)
        if self.kind == KIND_DAILY:
            return "每天 {}".format(format_time(hour, minute))
        days = sorted(set(self.weekdays)) or [0]
        return "{} {}".format(
            "、".join(WEEKDAY_LABELS[day] for day in days),
            format_time(hour, minute),
        )

    def next_run(self, after=None):
        """Epoch seconds of the next due time strictly after ``after``."""
        now = float(after if after is not None else time.time())
        if self.kind == KIND_INTERVAL:
            return now + max(1, int(self.minutes)) * 60.0

        hour, minute = _parse_time(self.time)
        start = datetime.fromtimestamp(now)
        candidate = start.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if self.kind == KIND_DAILY:
            if candidate.timestamp() <= now:
                candidate += timedelta(days=1)
            return candidate.timestamp()

        days = sorted(set(self.weekdays)) or [0]
        for offset in range(0, 8):
            day = candidate + timedelta(days=offset)
            if day.weekday() in days and day.timestamp() > now:
                return day.timestamp()
        return candidate.timestamp() + 7 * 86400.0


def new_automation_id():
    return "auto_{}".format(uuid.uuid4().hex[:12])


@dataclass
class AutomationRecord:
    automation_id: str = field(default_factory=new_automation_id)
    title: str = ""
    prompt: str = ""
    schedule: Schedule = field(default_factory=Schedule)
    enabled: bool = True
    lifecycle: str = LIFECYCLE_ACTIVE
    run_count: int = 0
    workspace_id: str = ""
    workspace_name: str = ""
    next_run_at: float = 0.0
    last_run_at: float = 0.0
    created_at: float = field(default_factory=time.time)
    runs: list = field(default_factory=list)

    # ------------------------------------------------------------------
    def touch(self):
        self.next_run_at = self.schedule.next_run(time.time()) if self.enabled else 0.0

    def to_dict(self):
        return {
            "automation_id": self.automation_id,
            "title": self.title,
            "prompt": self.prompt,
            "schedule": self.schedule.to_dict(),
            "enabled": self.enabled,
            "lifecycle": self.lifecycle,
            "run_count": self.run_count,
            "workspace_id": self.workspace_id,
            "workspace_name": self.workspace_name,
            "next_run_at": self.next_run_at,
            "last_run_at": self.last_run_at,
            "created_at": self.created_at,
            "runs": [dict(run) for run in self.runs],
        }

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict) or not payload.get("automation_id"):
            return None
        record = cls(
            automation_id=str(payload["automation_id"]),
            title=str(payload.get("title") or ""),
            prompt=str(payload.get("prompt") or ""),
            schedule=Schedule.from_dict(payload.get("schedule")),
            enabled=bool(payload.get("enabled", True)),
            lifecycle=str(payload.get("lifecycle") or LIFECYCLE_ACTIVE),
            run_count=int(payload.get("run_count") or 0),
            workspace_id=str(payload.get("workspace_id") or ""),
            workspace_name=str(payload.get("workspace_name") or ""),
            next_run_at=float(payload.get("next_run_at") or 0.0),
            last_run_at=float(payload.get("last_run_at") or 0.0),
            created_at=float(payload.get("created_at") or time.time()),
            runs=[dict(run) for run in payload.get("runs") or [] if isinstance(run, dict)],
        )
        if record.lifecycle not in STATUS_LABELS:
            record.lifecycle = LIFECYCLE_ACTIVE
        return record

    # ------------------------------------------------------------------
    def prompt_summary(self, limit=110):
        """One-paragraph summary for the card's two-line description."""
        text = " ".join((self.prompt or "").split())
        return text[: limit - 1] + "…" if len(text) > limit else text

    def status_label(self):
        return STATUS_LABELS.get(self.lifecycle, STATUS_LABELS[LIFECYCLE_ACTIVE])

    def add_run(self, status, session_id="", command_id="", detail=""):
        run = {
            "run_id": "run_{}".format(uuid.uuid4().hex[:8]),
            "started_at": 0.0 if status == "queued" else time.time(),
            "status": status,
            "session_id": session_id or "",
            "command_id": command_id,
            "detail": detail,
        }
        self.runs.insert(0, run)
        del self.runs[20:]
        self.run_count += 1
        self.last_run_at = time.time()
        if status == "failed":
            self.lifecycle = LIFECYCLE_FAILED
        elif self.enabled:
            self.lifecycle = LIFECYCLE_COMPLETED if status == "completed" else LIFECYCLE_ACTIVE
        self.touch()
        return run

    def update_run(self, run, status, run_id="", detail=""):
        if run["status"] not in PENDING_RUNS:
            return
        if status == "running":
            run.update(started_at=time.time(), agent_run_id=run_id)
        else:
            run.update(finished_at=time.time(), detail=detail)
            if status in ("failed", "incomplete", "interrupted") and self.enabled:
                self.lifecycle = LIFECYCLE_FAILED
            elif status == "completed" and self.enabled:
                self.lifecycle = LIFECYCLE_COMPLETED
        run["status"] = status

    def last_run_label(self):
        if self.runs and (self.enabled or self.runs[0].get("status") in PENDING_RUNS):
            return RUN_LABELS.get(self.runs[0].get("status"), "")
        return ""
