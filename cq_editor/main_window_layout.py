# -*- coding: utf-8 -*-
"""Main-window layout and dock pane construction (kept out of MainWindow)."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QMainWindow,
    QProxyStyle,
    QSplitter,
    QStackedWidget,
    QStyle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .widgets.viewer import OCCViewer
from .widgets.diagnostic_banner import DiagnosticBanner
from .widgets.object_tree import ObjectTree
from .widgets.debugger import Debugger, LocalsView
from .widgets.editor import Editor
from .widgets.console import ConsoleWidget
from .widgets.log import LogViewer
from .widgets.traceback_viewer import TracebackPane
from .widgets.cq_object_inspector import CQObjectInspector
from .widgets.task_sidebar import TaskSidebar
from .widgets.ai_assistant_panel import AIAssistantPanel
from .pages import PageHost
from .object_inspector_host import attach_inline_inspector
from .utils import dock


class DockSeparatorStyle(QProxyStyle):
    """Widens the dock separators so that they are easier to grab (#277)."""

    def pixelMetric(self, metric, option=None, widget=None):
        extent = super(DockSeparatorStyle, self).pixelMetric(metric, option, widget)
        if metric == QStyle.PM_DockWidgetSeparatorExtent:
            return max(extent, 6)
        return extent


def build_layout(win):
    """Builds the 3-column shell: [task sidebar | AI assistant | workspace]."""
    win.components = {}
    win.docks = {}
    win._advanced_mode = False

    win.main_splitter = QSplitter(Qt.Horizontal, win)
    win.main_splitter.setObjectName("main_horizontal_splitter")
    win.main_splitter.setChildrenCollapsible(False)

    win.area_left = TaskSidebar(win, win)
    win.area_left.setMinimumWidth(240)
    win.area_left.setMaximumWidth(460)

    win.area_bottom_right = AIAssistantPanel(win, win)
    win.area_bottom_right.setMinimumWidth(300)
    win.area_bottom_right.setMaximumWidth(560)
    win.registerComponent("ai_assistant", win.area_bottom_right)

    win.area_top_right = QMainWindow(win)
    win.area_top_right.setObjectName("area3_top_right")
    win.area_top_right.setWindowFlags(Qt.Widget)

    win.viewer = OCCViewer(win.area_top_right)
    win.diagnostic_banner = DiagnosticBanner(win.area_top_right)

    # The banner sits above the viewport as a full-width strip. It is hidden
    # until a script fails, so the canvas still owns the whole workspace.
    canvas_host = QWidget(win.area_top_right)
    canvas_layout = QVBoxLayout(canvas_host)
    canvas_layout.setContentsMargins(0, 0, 0, 0)
    canvas_layout.setSpacing(0)
    canvas_layout.addWidget(win.diagnostic_banner)
    canvas_layout.addWidget(win.viewer.canvas, 1)
    win.area_top_right.setCentralWidget(canvas_host)
    win.registerComponent("viewer", win.viewer)

    win.main_splitter.addWidget(win.area_left)
    win.main_splitter.addWidget(win.area_bottom_right)

    # The workspace column is a stack: the CAD canvas is page 0, and the
    # automations / plugin-market pages slide in over it (ZCode's main view).
    win.workspace_stack = QStackedWidget(win.main_splitter)
    win.workspace_stack.setObjectName("workspace_stack")
    win.workspace_stack.addWidget(win.area_top_right)
    controller = getattr(getattr(win.area_bottom_right, "presenter", None), "controller", None)
    win.page_host = PageHost(win, win.workspace_stack, controller=controller)
    win.workspace_stack.addWidget(win.page_host)
    win.main_splitter.addWidget(win.workspace_stack)

    win.main_splitter.setSizes([264, 330, 880])
    win.main_splitter.setStretchFactor(2, 1)
    win.setCentralWidget(win.main_splitter)

    win._separator_style = DockSeparatorStyle()
    win.area_top_right.setStyle(win._separator_style)


def prepare_panes(win):
    """Creates the editor, console, log, traceback, locals and object panes."""
    area = win.area_top_right
    area.setCorner(Qt.BottomLeftCorner, Qt.BottomDockWidgetArea)
    area.setCorner(Qt.BottomRightCorner, Qt.BottomDockWidgetArea)
    area.setTabPosition(Qt.RightDockWidgetArea, QTabWidget.North)
    area.setTabPosition(Qt.BottomDockWidgetArea, QTabWidget.North)

    # ---- right: model tree, with topology inspection inline below it ----
    object_tree = ObjectTree(area)
    inspector = CQObjectInspector(area)
    win.registerComponent(
        "object_tree",
        object_tree,
        lambda c: dock(c, "模型结构树", area, defaultArea="right", name="object_tree"),
    )
    win.registerComponent("cq_object_inspector", inspector)
    attach_inline_inspector(object_tree, inspector)

    # ---- bottom: editor + console + log + traceback + locals (tabbed) ----
    win.registerComponent(
        "editor",
        Editor(area),
        lambda c: dock(c, "代码编辑器", area, defaultArea="bottom", name="editor"),
    )
    win.registerComponent(
        "console",
        ConsoleWidget(namespace={}),
        lambda c: dock(c, "控制台", area, defaultArea="bottom", name="console"),
    )
    win.registerComponent(
        "log",
        LogViewer(area),
        lambda c: dock(c, "运行日志", area, defaultArea="bottom", name="log"),
    )
    win.registerComponent(
        "traceback",
        TracebackPane(area),
        lambda c: dock(c, "异常堆栈", area, defaultArea="bottom", name="traceback"),
    )
    win.registerComponent(
        "locals",
        LocalsView(area),
        lambda c: dock(c, "局部变量", area, defaultArea="bottom", name="locals"),
    )

    editor_dock = win.docks["editor"]
    for name in ("console", "log", "traceback", "locals"):
        area.tabifyDockWidget(editor_dock, win.docks[name])
    editor_dock.raise_()

    win.registerComponent("debugger", Debugger(win))

    for d in win.docks.values():
        # Tab bars already name each pane; hiding the redundant title bars
        # keeps the workspace compact (View menu still toggles every dock).
        d.setTitleBarWidget(QWidget())
        d.show()

    area.resizeDocks([editor_dock], [300], Qt.Vertical)
    area.resizeDocks([win.docks["object_tree"]], [300], Qt.Horizontal)


def save_window_state(win):
    """Saves geometry, the column split, and the editor dock side."""
    win.settings.setValue("geometry", win.saveGeometry())
    if hasattr(win, "main_splitter"):
        win.settings.setValue("mainSplitter", win.main_splitter.saveState())
    editor = getattr(win, "docks", {}).get("editor")
    if editor is not None:
        left = win.area_top_right.dockWidgetArea(editor) == Qt.LeftDockWidgetArea
        win.settings.setValue("ui/editorDock", "left" if left else "bottom")


def restore_window_state(win):
    """Restores geometry and splitter widths; docks always use the new layout."""
    win.main_splitter.setSizes([264, 330, 880])

    if win.settings.value("geometry"):
        win.restoreGeometry(win.settings.value("geometry"))
    if win.settings.value("mainSplitter"):
        win.main_splitter.restoreState(win.settings.value("mainSplitter"))

    # Stale Qt dock blobs from the old layout could hide whole panes.
    for key in ("area3State", "layoutVersion"):
        if win.settings.contains(key):
            win.settings.remove(key)

    if win.settings.value("ui/editorDock") == "left":
        dock_editor(win, Qt.LeftDockWidgetArea)

    ensure_pane_sizes(win)
    QTimer.singleShot(0, lambda: ensure_pane_sizes(win))
    QTimer.singleShot(150, lambda: fit_viewer(win))


def fit_viewer(win):
    """Fits the model once the canvas has its final on-screen size."""
    viewer = win.components.get("viewer")
    if viewer is None:
        return
    try:
        if not viewer.preferences["Fit automatically"]:
            return
        viewer.fit()
        viewer.redraw()
    except Exception:
        pass


def ensure_pane_sizes(win):
    """Keeps restored docks usable even if the saved layout was cramped."""
    area = win.area_top_right
    editor = win.docks.get("editor")
    if editor is not None and area.dockWidgetArea(editor) == Qt.BottomDockWidgetArea:
        if editor.height() < 220:
            area.resizeDocks([editor], [280], Qt.Vertical)
    tree = win.docks.get("object_tree")
    if tree is not None and area.dockWidgetArea(tree) == Qt.RightDockWidgetArea:
        if tree.width() < 200:
            area.resizeDocks([tree], [260], Qt.Horizontal)


def dock_editor(win, area_side):
    """Moves the code editor dock to the left or bottom area."""
    area = win.area_top_right
    dock_widget = win.docks.get("editor")
    if dock_widget is None:
        return
    area.addDockWidget(area_side, dock_widget)
    dock_widget.show()
    dock_widget.raise_()
    if area_side == Qt.LeftDockWidgetArea:
        area.resizeDocks([dock_widget], [430], Qt.Horizontal)
    else:
        area.resizeDocks([dock_widget], [300], Qt.Vertical)
