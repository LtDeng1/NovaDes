# -*- coding: utf-8 -*-
"""Actions for the automations page: run, toggle, delete and form navigation.

Kept apart from ``automations_page`` so the page module stays a view and every
file stays within the 300-line limit (same split style as the task sidebar).
"""

from __future__ import annotations

from ..automations import TEMPLATES

VIA_CHAT_PROMPT = (
    "帮我创建一个定时任务：每个工作日 9 点汇总当前工作区的建模进度和待处理报错。"
)


def create_via_chat(page):
    page.openSessionRequested.emit(VIA_CHAT_PROMPT)


def use_template(page, key):
    template = next((item for item in TEMPLATES if item.key == key), None)
    if template is None:
        return
    page.show_draft(template.title, template.prompt, template.schedule)


def edit_by_id(page, automation_id):
    record = page.store.get(automation_id)
    if record is not None:
        page.show_form(record)


def run_by_id(page, automation_id):
    record = page.store.get(automation_id)
    if record is not None:
        page.runRequested.emit(record)


def toggle_by_id(page, automation_id, enabled):
    record = page.store.get(automation_id)
    if record is None:
        return
    record.enabled = bool(enabled)
    record.lifecycle = "active" if enabled else "paused"
    page.store.save_record(record)
    page.reload()
    page.statusMessage.emit(
        "已{}「{}」。".format("继续" if enabled else "暂停", record.title)
    )


def delete_record(page, automation_id):
    record = page.store.get(automation_id)
    if record is None:
        return
    page.store.remove(automation_id)
    page.show_list()
    page.statusMessage.emit("已删除「{}」。".format(record.title))


def on_form_submitted(page, record):
    page.show_list()
    page.statusMessage.emit("已保存定时任务「{}」。".format(record.title))
