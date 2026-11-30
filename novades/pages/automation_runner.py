"""Submit automations to the existing Agent and persist their real outcomes."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Qt, Slot

from ..agent.events import EventType
from ..agent.storage import workspace_key
from ..automations.model import PENDING_RUNS
from ..main_window_tasks import blank_workspace
from ..tasks import STATUS_ACTIVE
from ..widgets.task_sidebar_tasks import activate_item, add_task

_TERMINAL = {
    EventType.RUN_COMPLETED: "completed",
    EventType.RUN_INCOMPLETE: "incomplete",
    EventType.RUN_FAILED: "failed",
    EventType.RUN_CANCELLED: "cancelled",
}


class AutomationRunner(QObject):
    def __init__(self, host, store, controller):
        super().__init__(host)
        self.host = host
        self.store = store
        self.controller = controller
        self.commands = {}
        self.runs = {}
        interrupted = False
        for record in store.automations:
            for run in record.runs:
                if run.get("status") in PENDING_RUNS:
                    record.update_run(run, "interrupted", detail="上次退出时任务尚未结束")
                    interrupted = True
        if interrupted:
            store.save()
            host.automations_page.reload()
        controller.eventReceived.connect(self.on_event, Qt.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def tick(self):
        now = time.time()
        due = [
            record for record in self.store.automations
            if record.enabled and record.next_run_at and record.next_run_at <= now
        ]
        if due:
            self.submit(min(due, key=lambda record: record.next_run_at), scheduled=True)

    def submit(self, record, scheduled=False):
        win = self.host.main_window
        controller = self.controller
        if not controller.is_configured or controller.busy or controller.queue_items() or self.commands or self.runs:
            if not scheduled:
                self.host._notify("请配置 AI 模型并等待当前任务结束。")
            return False
        editor = win.components.get("editor")
        if getattr(editor, "modified", False) and (
            getattr(editor, "filename", "") or not win.area_left.active_task_id
        ):
            if not scheduled:
                self.host._notify("请先保存当前脚本，再运行自动化。")
            return False

        sidebar = win.area_left
        project = (
            sidebar.project_store.get(record.workspace_id)
            if record.workspace_id else sidebar.selected_project_record()
        )
        if project is None or not Path(project.path).is_dir():
            return self.fail(record, "自动化的目标工作区不可用。")
        item = add_task(
            sidebar, record.title, status=STATUS_ACTIVE, code="",
            project=project.name, workspace_id=project.project_id,
        )
        if (
            not activate_item(sidebar, item)
            or workspace_key(controller.host.workspace_root()) != workspace_key(project.path)
        ):
            return self.fail(record, "无法打开自动化的目标工作区。")
        blank_workspace(win)

        identity = controller.submit_task("定时任务「{}」：{}".format(record.title, record.prompt))
        if identity is None:
            return self.fail(record, "AI 助手未能接收自动化任务。")
        if not record.workspace_id:
            record.workspace_id = project.project_id
            record.workspace_name = project.name
        run = record.add_run("queued", identity.session_id, identity.command_id)
        self.commands[identity.command_id] = (record.automation_id, run)
        self.save()
        self.host._notify("已提交「{}」。".format(record.title))
        return True

    def fail(self, record, detail):
        record.add_run("failed", detail=detail)
        self.save()
        self.host._notify(detail)
        return False

    @Slot(object)
    def on_event(self, event):
        if event.type in (EventType.RUN_STARTED, EventType.QUEUE_REMOVED):
            pending = self.commands.pop(event.data.get("command_id"), None)
            if pending is None:
                return
            if event.type == EventType.RUN_STARTED:
                self.runs[event.run_id] = pending
                status = "running"
            else:
                status = "cancelled"
        elif event.type in _TERMINAL:
            pending = self.runs.pop(event.run_id, None)
            if pending is None:
                return
            status = _TERMINAL[event.type]
            if event.type == EventType.RUN_FAILED and event.data.get("paused"):
                status = "paused"
        else:
            return
        automation_id, run = pending
        record = self.store.get(automation_id)
        if record is not None:
            detail = str(event.data.get("error") or event.data.get("message") or "")
            record.update_run(run, status, event.run_id, detail[:500])
            self.save()

    def shutdown(self):
        self.timer.stop()
        try:
            self.controller.eventReceived.disconnect(self.on_event)
        except (RuntimeError, TypeError):
            pass

    def save(self):
        if not self.store.save():
            self.host._notify("自动化运行记录无法保存。")
        self.host.automations_page.reload()
