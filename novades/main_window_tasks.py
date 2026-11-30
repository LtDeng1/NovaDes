# -*- coding: utf-8 -*-
"""New-task flow wiring: File menu, sidebar button and agent panel.

Split out of ``main_window_actions`` so that the module keeps a single job
and every file stays under the 300-line limit.
"""

from __future__ import annotations

NEW_TASK_TOOLTIP = "新建任务 (Ctrl+Shift+N)"


def new_task(win, prompt=None, project=None):
    """Entry point shared by the File menu and the sidebar row."""
    return win.area_left.start_new_task(prompt=prompt, project=project)


def restore_last_task(win):
    """Reopens the task that was active at the previous shutdown.

    Startup no longer calls this: the default workspace opens blank.  The
    hook stays available for a future "reopen last task" setting.
    """
    sidebar = getattr(win, "area_left", None)
    if sidebar is None:
        return False
    return bool(sidebar.restore_last_task())


def blank_workspace(win):
    """Leaves the default workspace empty: no sample script, no model.

    An open workspace-app panel is left alone, but its sample preview steps
    aside: the robot example is a preview, not part of the model, and the new
    workspace must own the viewer.  The panel itself stays open.
    """
    apps = getattr(getattr(win, "page_host", None), "workspace_apps", None)
    editor = win.components.get("editor")
    if editor is not None:
        try:
            editor.set_text("")
            # Dropping the restored filename keeps the title bar honest and
            # stops the next start from re-opening the old script.
            if getattr(editor, "filename", ""):
                editor.filename = ""
                win.handle_filename_change("")
            editor.reset_modified()
        except Exception:  # noqa: BLE001 - startup must not fail here
            pass
    # The editor restores its last file through QSettings on every start;
    # clearing that key keeps a fresh workspace blank next time too.
    settings = getattr(win, "settings", None)
    if settings is not None:
        try:
            name = getattr(editor, "name", "") or "代码编辑器"
            settings.remove("{}/state".format(name))
        except Exception:  # noqa: BLE001 - optional persistence
            pass
    debugger = win.components.get("debugger")
    if debugger is not None:
        try:
            debugger.set_script("")
        except Exception:  # noqa: BLE001 - optional component
            pass
    tree = win.components.get("object_tree")
    if tree is not None:
        try:
            tree.removeObjects()
        except Exception:  # noqa: BLE001 - optional component
            pass
    # The sample steps aside before the viewer erases every AIS object; the
    # panel itself stays open.
    if apps is not None:
        remove = getattr(apps, "remove_example", None)
        if callable(remove):
            try:
                remove()
            except Exception:  # noqa: BLE001 - preview cleanup is best-effort
                pass
    viewer = win.components.get("viewer")
    if viewer is not None:
        try:
            viewer.clear()
            viewer.redraw()
        except Exception:  # noqa: BLE001 - viewport may not be ready yet
            pass


def refresh_new_task_state(win):
    """Grey out "new task" while the agent is busy, ZCode-style."""
    sidebar = getattr(win, "area_left", None)
    action = getattr(win, "action_new_task", None)
    presenter = _presenter(win)
    busy = _busy(presenter)
    configured = _configured(presenter)

    if busy:
        reason = "请先停止当前任务再新建任务"
    elif not configured:
        reason = NEW_TASK_TOOLTIP + " · 发送消息前需配置模型"
    else:
        reason = NEW_TASK_TOOLTIP

    if action is not None:
        action.setEnabled(not busy)
        action.setToolTip(reason)
    if sidebar is not None:
        sidebar.set_new_task_state(not busy, reason)


def prepare_task_wiring(win):
    """Connects panel/controller signals once the layout exists."""
    panel = getattr(win, "area_bottom_right", None)
    presenter = getattr(panel, "presenter", None)
    if presenter is not None:
        # Bind to the window (a QObject) so worker-thread emissions are
        # queued onto the UI thread instead of touching widgets directly.
        refresh = getattr(win, "refresh_new_task_state", None)
        controller = getattr(presenter, "controller", None)
        busy_signal = getattr(controller, "busyChanged", None)
        if busy_signal is not None:
            if callable(refresh):
                busy_signal.connect(refresh)
            else:
                busy_signal.connect(
                    lambda _busy=False: refresh_new_task_state(win)
                )
        required = getattr(controller, "configurationRequired", None)
        if required is not None:
            required.connect(lambda: refresh_new_task_state(win))
    if panel is not None and hasattr(panel, "promptSubmitted"):
        panel.promptSubmitted.connect(
            lambda text, _model: _promote_prompt(win, text)
        )
    run_state = getattr(panel, "agentRunState", None)
    if run_state is not None:
        run_state.connect(lambda state: _apply_run_state(win, state))
    _show_default_project(win)
    refresh_new_task_state(win)


def _apply_run_state(win, state):
    """Keeps the task row's status in step with a run's lifecycle."""
    sidebar = getattr(win, "area_left", None)
    applier = getattr(sidebar, "apply_run_state", None)
    if callable(applier):
        applier(state)


def _show_default_project(win):
    """The composer starts on the default workspace project, like ZCode."""
    sidebar = getattr(win, "area_left", None)
    panel = getattr(win, "area_bottom_right", None)
    if sidebar is None or panel is None:
        return
    current = getattr(panel, "selected_project", "")
    if current not in ("", "选择项目"):
        return
    record = sidebar.selected_project_record()
    setter = getattr(panel, "set_project_label", None)
    if record is not None and callable(setter):
        setter(record.name)


def _promote_prompt(win, text):
    sidebar = getattr(win, "area_left", None)
    if sidebar is not None:
        sidebar.promote_active_task(text)


def _presenter(win):
    return getattr(getattr(win, "area_bottom_right", None), "presenter", None)


def _busy(presenter):
    controller = getattr(presenter, "controller", None)
    try:
        return bool(controller.busy) if controller is not None else False
    except Exception:  # noqa: BLE001 - state refresh must never crash
        return False


def _configured(presenter):
    controller = getattr(presenter, "controller", None)
    try:
        return bool(controller.is_configured) if controller is not None else True
    except Exception:  # noqa: BLE001 - assume configured when unknown
        return True
