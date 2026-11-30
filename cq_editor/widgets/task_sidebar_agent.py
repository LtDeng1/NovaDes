# -*- coding: utf-8 -*-
"""Agent/panel accessors shared by the sidebar task modules."""

from __future__ import annotations


def panel(sidebar):
    main_window = sidebar.main_window
    return getattr(main_window, "area_bottom_right", None) if main_window else None


def presenter(sidebar):
    return getattr(panel(sidebar), "presenter", None)


def session(sidebar):
    controller = getattr(presenter(sidebar), "controller", None)
    return getattr(controller, "session", None)


def agent_busy(sidebar):
    controller = getattr(presenter(sidebar), "controller", None)
    try:
        return bool(controller.busy) if controller is not None else False
    except Exception:  # noqa: BLE001 - never trap the UI on a guard
        return False


def notify(sidebar, text, kind="warning"):
    view = getattr(panel(sidebar), "chat_view", None)
    if view is not None and hasattr(view, "append_notice"):
        view.append_notice(text, kind)
        return
    status = getattr(sidebar.main_window, "status_label", None)
    if status is not None:
        status.setText(text)


def set_new_task_state(sidebar, enabled, reason=""):
    button = getattr(sidebar, "btn_new_task", None)
    if button is None:
        return
    button.setEnabled(bool(enabled))
    if reason:
        button.setToolTip(reason)
