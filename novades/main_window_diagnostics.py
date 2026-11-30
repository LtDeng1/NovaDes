# -*- coding: utf-8 -*-
"""Workspace presentation modes and the standard-mode error workflow.

The product has two audiences: CAD users who should not face a Python IDE, and
script authors who need the full editor/debugger surface. The standard mode
keeps only the code editor; advanced mode reveals console, log, traceback and
locals panes on demand.
"""

import sys
import traceback

ADVANCED_SETTING = "ui/advancedMode"
DIAGNOSTIC_DOCKS = ("console", "log", "traceback", "locals")


def _as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def restore_advanced_mode(win):
    """Restores the saved workspace mode after menus and docks exist."""
    win._advanced_mode = _as_bool(win.settings.value(ADVANCED_SETTING, False))
    apply_advanced_mode(win, win._advanced_mode)


def set_advanced_mode(win, enabled):
    """Switches workspace mode and persists the choice."""
    enabled = bool(enabled)
    win._advanced_mode = enabled
    win.settings.setValue(ADVANCED_SETTING, enabled)
    apply_advanced_mode(win, enabled)


def apply_advanced_mode(win, enabled):
    """Shows or hides the developer-oriented docks and toolbar actions."""
    enabled = bool(enabled)
    win._advanced_mode = enabled

    for name in DIAGNOSTIC_DOCKS:
        dock = win.docks.get(name)
        if dock is None:
            continue
        action = getattr(win, "dock_view_actions", {}).get(name)
        if action is not None:
            action.setVisible(enabled)
        if enabled:
            dock.show()
        else:
            dock.hide()

    for action in getattr(win, "_debug_toolbar_actions", []):
        action.setVisible(enabled)

    # Console/log menu commands are developer tools too.
    for name in ("console", "log"):
        component = win.components.get(name)
        if component is None:
            continue
        for actions in component.menuActions().values():
            for action in actions:
                action.setVisible(enabled)

    editor = win.docks.get("editor")
    if not enabled and editor is not None and editor.isVisible():
        editor.raise_()

    action = getattr(win, "action_advanced_mode", None)
    if action is not None and action.isChecked() != enabled:
        blocked = action.blockSignals(True)
        action.setChecked(enabled)
        action.blockSignals(blocked)


def handle_traceback(win, exc_info, code):
    """Updates status, log and the inline banner after a render attempt."""
    banner = getattr(win, "diagnostic_banner", None)
    assistant = win.components.get("ai_assistant")

    if exc_info:
        err_msg = "".join(traceback.format_exception(*exc_info))
        try:
            sys.stderr.write("\n[错误异常] {}\n".format(err_msg))
        except Exception:
            pass
        if hasattr(win, "status_label"):
            win.status_label.setText("执行出错: {}".format(exc_info[1]))
        if banner is not None:
            banner.show_error(exc_info, code or "")
        if assistant is not None:
            assistant.set_status("error", "脚本出错")
    else:
        if hasattr(win, "status_label"):
            win.status_label.setText("就绪")
        if banner is not None:
            banner.clear_error()
        if assistant is not None:
            assistant.set_status("ready", "就绪")
            if hasattr(assistant, "last_error_context"):
                assistant.last_error_context = None


def open_code_line(win, line):
    """Brings the editor forward and jumps to the failing line."""
    dock = win.docks.get("editor")
    if dock is not None:
        dock.show()
        dock.raise_()

    editor = win.components.get("editor")
    if editor is not None and line:
        try:
            editor.go_to_line(int(line))
            editor.setFocus()
        except Exception:
            pass


def open_traceback(win):
    """Reveals the raw traceback pane, switching to advanced mode if needed."""
    set_advanced_mode(win, True)
    dock = win.docks.get("traceback")
    if dock is not None:
        dock.show()
        dock.raise_()


def send_error_to_ai(win):
    """Hands the current inline error to the assistant as conversation context."""
    banner = getattr(win, "diagnostic_banner", None)
    if banner is None or not banner.has_error():
        return

    assistant = win.components.get("ai_assistant")
    if assistant is None:
        return

    summary, detail, code, traceback_text = banner.error_context()
    if hasattr(assistant, "attach_error_context"):
        assistant.attach_error_context(summary, detail, code, traceback_text)
