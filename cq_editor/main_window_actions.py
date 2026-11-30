# -*- coding: utf-8 -*-
"""Signal wiring and file-loading helpers split out of MainWindow."""

import os
from pathlib import Path

from . import main_window_diagnostics as diagnostics
from . import main_window_model_status as model_status
from . import main_window_tasks as tasks_mod
from .widgets.upload_dialog import UploadDialog


def prepare_actions(win):
    """Connects component signals (editor / debugger / object tree / viewer)."""
    c = win.components

    # Task/menu/panel wiring must also work when a component is missing.
    tasks_mod.prepare_task_wiring(win)
    model_status.prepare(win)

    debugger = c.get("debugger")
    object_tree = c.get("object_tree")
    viewer = c.get("viewer")
    if debugger is None or object_tree is None or viewer is None:
        return

    # ---- editor <-> debugger ----
    editor = c.get("editor")
    if editor is not None:
        editor.triggerRerender.connect(lambda *_: debugger.render())
        editor.statusChanged.connect(win.update_statusbar)
        editor.sigFilenameChanged.connect(win.handle_filename_change)

    traceback_pane = c.get("traceback")
    if traceback_pane is not None:
        debugger.sigTraceback.connect(traceback_pane.addTraceback)
    if editor is not None and traceback_pane is not None:
        traceback_pane.sigHighlightLine.connect(editor.go_to_line)
        debugger.sigLineChanged.connect(editor.set_debug_line)
        debugger.sigDebugging.connect(
            lambda active: None if active else editor.clear_debug_line()
        )

    debugger.sigTraceback.connect(
        lambda exc, msg: handle_debugger_traceback(win, exc, msg)
    )

    banner = getattr(win, "diagnostic_banner", None)
    if banner is not None:
        banner.viewCodeRequested.connect(
            lambda line: diagnostics.open_code_line(win, line)
        )
        banner.showDetailsRequested.connect(lambda: diagnostics.open_traceback(win))
        banner.askAiRequested.connect(lambda: diagnostics.send_error_to_ai(win))

    console = c.get("console")
    if console is not None:
        debugger.sigLocals.connect(console.push_vars)

    locals_view = c.get("locals")
    if locals_view is not None:
        debugger.sigLocals.connect(locals_view.update_frame)
        debugger.sigLocalsChanged.connect(locals_view.update_frame)

    inspector = c.get("cq_object_inspector")
    if inspector is not None:
        object_tree.sigCQObjectSelected.connect(inspector.setObject)
        inspector.sigRemoveObjects.connect(viewer.remove_items)
        inspector.sigDisplayObjects.connect(viewer.display_many)
        debugger.sigRendered.connect(lambda *_: inspector.clear_highlight())
        object_tree.sigObjectsRemoved.connect(lambda *_: inspector.clear_highlight())

    # ---- object tree / viewer ----
    debugger.sigRendered.connect(object_tree.addObjects)
    debugger.sigCQChanged.connect(object_tree.addObjects)
    debugger.sigDebugging.connect(object_tree.stashObjects)

    # The one-list overload needs an untyped wrapper: connecting the overloaded
    # display_many slot directly makes PySide resolve the wrong signature, so
    # helper axes and single-object additions would never reach the viewport.
    object_tree.sigObjectsAdded[list].connect(
        lambda items: viewer.display_many(items)
    )
    object_tree.sigObjectsAdded[list, bool].connect(viewer.display_many)
    object_tree.sigHelperToggled.connect(viewer.set_helper_visible)
    object_tree.sigObjectsRemoved.connect(viewer.remove_items)
    object_tree.sigObjectPropertiesChanged.connect(viewer.redraw)
    object_tree.sigAISObjectsSelected.connect(viewer.set_selected)
    object_tree.sigHelpersResized.connect(viewer.redisplay)
    object_tree.sigDisplayModesChanged.connect(viewer.apply_display_modes)
    object_tree.sigGlobalModeChanged.connect(viewer.sync_global_actions)
    viewer.sigGlobalModeChanged.connect(object_tree.setGlobalMode)
    viewer.sigObjectSelected.connect(object_tree.handleGraphicalSelection)


def handle_debugger_traceback(win, exc, msg):
    """Routes render failures to the inline banner and status bar."""
    diagnostics.handle_traceback(win, exc, msg)
    model_status.record_run_error(win, exc, msg)


def render_code(win, code, path=None):
    """Executes and renders build123d / CAD python code in the 3D viewer."""
    editor = win.components.get("editor")
    if editor is not None and editor.toPlainText() != code:
        # An empty script is meaningful: switching to a blank task must clear
        # the previous task's code instead of leaving it on screen.
        editor.set_text(code)

    debugger = win.components.get("debugger")
    if debugger is not None:
        if hasattr(win, "status_label"):
            win.status_label.setText("渲染中…")
        debugger.set_script(code, path)
        debugger.render()


def load_script_file(win, filename):
    """Loads .py / .step / .stl files and renders them."""
    if not os.path.exists(filename):
        return
    p = Path(filename)
    ext = p.suffix.lower()
    editor = win.components.get("editor")

    if ext in (".step", ".stp"):
        code = f"""from build123d import *
part = import_step(r"{p}")
show_object(part)
"""
        render_code(win, code, filename)
    elif ext == ".stl":
        code = f"""from build123d import *
part = import_stl(r"{p}")
show_object(part)
"""
        render_code(win, code, filename)
    else:
        if editor is not None:
            editor.load_from_file(str(filename))
            code = editor.toPlainText()
        else:
            with open(filename, "r", encoding="utf-8") as f:
                code = f.read()
        render_code(win, code, filename)

    win.handle_filename_change(os.path.basename(filename))


def upload_model(win):
    """Uploads selected models to an online service for manufacturing/analysis."""
    obj_tree = win.components["object_tree"]
    selected = [
        item
        for item in obj_tree.tree.selectedItems()
        if item.parent() is obj_tree.CQ
    ]
    dlg = UploadDialog(
        win,
        win.components["object_tree"],
        editor=None,
        selected_shapes=[item.shape for item in selected],
    )
    dlg.exec_()
