# -*- coding: utf-8 -*-
"""Menu-bar / toolbar / status-bar construction split out of MainWindow."""

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDockWidget, QLabel, QToolBar

from .icons import icon
from .main_window_diagnostics import DIAGNOSTIC_DOCKS
from .widgets.model_status_badge import DeliveryStatusBadge, ModelStatusBadge


def prepare_menubar(win):
    """Builds the six top-level menus and fills them from components."""
    menu = win.menuBar()

    menu_file = menu.addMenu("文件(&F)")
    menu_edit = menu.addMenu("编辑(&E)")
    menu_tools = menu.addMenu("工具(&T)")
    menu_run = menu.addMenu("运行(&R)")
    menu_view = menu.addMenu("视图(&V)")
    menu_help = menu.addMenu("帮助(&H)")
    win.menu_view = menu_view

    menus = {
        "File": menu_file,
        "Edit": menu_edit,
        "Run": menu_run,
        "Tools": menu_tools,
        "View": menu_view,
        "Help": menu_help,
    }

    for comp in win.components.values():
        _add_component_menus(menus, comp.menuActions())

    win.action_new_task = QAction(
        icon("new"), "新建任务(&N)", win,
        shortcut="ctrl+shift+N", triggered=win.new_task,
    )
    menu_file.addAction(win.action_new_task)
    menu_file.addSeparator()

    menu_file.addAction(
        QAction(
            icon("open"), "打开模型/脚本(&O)...", win,
            shortcut="ctrl+shift+O", triggered=win.open_file_dialog,
        )
    )

    menu_file.addSeparator()
    examples_menu = menu_file.addMenu("示例模型(&X)")
    populate_examples_menu(win, examples_menu)

    menu_file.addSeparator()
    menu_file.addAction(QAction("退出(&Q)", win, shortcut="ctrl+Q", triggered=win.close))

    # ---- view menu: panels, editor docking, docks, toolbar ----
    win._view_component_separator = menu_view.addSeparator()
    menu_view.addAction(
        QAction("切换任务栏", win, shortcut="Ctrl+B", triggered=win.toggle_task_sidebar)
    )
    menu_view.addAction(
        QAction("切换 AI 助手", win, shortcut="Ctrl+J", triggered=win.toggle_ai_panel)
    )
    menu_view.addAction(
        QAction("专注模式（收起侧栏）", win, shortcut="Ctrl+Shift+F", triggered=win.focus_mode)
    )

    win.action_advanced_mode = QAction(
        "高级模式（显示诊断面板）",
        win,
        checkable=True,
        checked=getattr(win, "_advanced_mode", False),
        triggered=win.toggle_advanced_mode,
    )
    menu_view.addAction(win.action_advanced_mode)

    editor_menu = menu_view.addMenu("代码编辑器位置")
    editor_menu.addAction(QAction("左侧停靠", win, triggered=win.dock_editor_left))
    editor_menu.addAction(QAction("底部停靠", win, triggered=win.dock_editor_bottom))

    menu_view.addSeparator()
    panel_menu = menu_view.addMenu("面板")
    win.dock_view_actions = {}
    for d in win.area_top_right.findChildren(QDockWidget):
        action = d.toggleViewAction()
        win.dock_view_actions[d.objectName()] = action
        panel_menu.addAction(action)
        if d.objectName() in DIAGNOSTIC_DOCKS:
            action.setVisible(getattr(win, "_advanced_mode", False))

    menu_view.addSeparator()
    menu_view.addAction(win.toolbar.toggleViewAction())

    # ---- workspace pages: automations and plugin skills ----
    menu_view.addSeparator()
    menu_view.addAction(
        QAction(
            icon("run"), "自动化", win, shortcut="Ctrl+Shift+A",
            triggered=lambda: win.page_host.open_page("automations"),
        )
    )
    menu_view.addAction(
        QAction(
            "插件技能", win, shortcut="Ctrl+Shift+P",
            triggered=lambda: win.page_host.open_page("plugins"),
        )
    )

    menu_edit.addAction(
        QAction(
            icon("preferences"), "首选项设置(&P)...", win,
            triggered=win.edit_preferences,
        )
    )

    menu_help.addAction(QAction(icon("help"), "NovaDes 文档", win, triggered=win.documentation))
    menu_help.addAction(QAction("build123d 官方文档", win, triggered=win.cq_documentation))
    menu_help.addAction(QAction(icon("about"), "关于 NovaDes(&A)", win, triggered=win.about))
    menu_help.addAction(QAction("检查更新...", win, triggered=win.check_for_cq_updates))

    menu_tools.addAction(QAction("上传模型...", win, triggered=win._upload_model))


def _add_component_menus(menus, comp_menu_dict):
    for name, action in comp_menu_dict.items():
        menus[name].addActions(action)


def _add_group(toolbar, actions):
    if not actions:
        return
    toolbar.addActions(actions)
    toolbar.addSeparator()


def prepare_toolbar(win):
    """Builds a grouped toolbar instead of one long row of cube icons."""
    tb = QToolBar("主工具栏", win.area_top_right)
    tb.setObjectName("MainToolbar")
    tb.setMovable(False)
    tb.setFloatable(False)
    tb.setIconSize(QSize(18, 18))
    tb.setToolButtonStyle(Qt.ToolButtonIconOnly)

    comps = win.components
    editor = comps.get("editor")
    if editor is not None:
        _add_group(tb, editor._actions.get("File", []))

    win._debug_toolbar_actions = []
    debugger = comps.get("debugger")
    if debugger is not None:
        run_actions = list(debugger._actions.get("Run", []))
        if run_actions:
            tb.addActions(run_actions)
            tb.addSeparator()
            # Only "render" belongs to the standard CAD toolbar; stepping and
            # breakpoints reappear with the advanced docking workspace.
            win._debug_toolbar_actions = run_actions[1:]
            for action in win._debug_toolbar_actions:
                action.setVisible(getattr(win, "_advanced_mode", False))

    viewer = comps.get("viewer")
    view_actions = viewer.toolbarActions() if viewer is not None else []
    # Every standard view is directly reachable. Hiding 仰视/后视/右视 behind a
    # "视角" overflow menu saved a few pixels but cost a click for the views
    # CAD users switch between most often.
    if len(view_actions) > 8:
        tb.addActions(view_actions[:8])
        tb.addSeparator()
        tb.addActions(view_actions[8:])
    else:
        tb.addActions(view_actions)
    win._view_toolbar_separator = tb.addSeparator()

    for key in ("object_tree", "cq_object_inspector"):
        comp = comps.get(key)
        if comp is not None:
            _add_group(tb, comp.toolbarActions())

    win.area_top_right.addToolBar(tb)
    win.toolbar = tb


def prepare_statusbar(win):
    win.model_status_badge = ModelStatusBadge(win)
    win.statusBar().insertPermanentWidget(0, win.model_status_badge)

    win.delivery_status_badge = DeliveryStatusBadge(win)
    win.statusBar().insertPermanentWidget(1, win.delivery_status_badge)

    win.status_label = QLabel("就绪", parent=win)
    win.status_label.setObjectName("status_text")
    win.statusBar().insertPermanentWidget(2, win.status_label)

    win.status_engine = QLabel("build123d · mm", parent=win)
    win.status_engine.setObjectName("status_engine")
    win.statusBar().insertPermanentWidget(3, win.status_engine)


def examples_dir():
    """Locates the bundled examples directory (dev or PyInstaller)."""
    import sys
    from pathlib import Path

    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "examples"
    return Path(__file__).parent.parent / "examples"


def populate_examples_menu(win, menu):
    """Lists example scripts as menu entries; disables the menu if missing."""
    examples = examples_dir()
    if not examples.is_dir():
        menu.setEnabled(False)
        return

    for path in sorted(examples.glob("*.py")):
        # Strip the leading "NN_" numbering prefix for the menu label.
        label = path.stem
        if len(label) > 3 and label[2] == "_" and label[:2].isdigit():
            label = label[3:]
        label = label.replace("_", " ").title()

        menu.addAction(
            QAction(
                label,
                win,
                triggered=lambda checked, p=path: win.load_script_file(str(p)),
            )
        )
