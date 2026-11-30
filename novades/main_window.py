# -*- coding: utf-8 -*-
"""
Main window for NovaDes: 3-column layout (task sidebar | AI assistant | workspace).

Menu/toolbar/status construction lives in main_window_menus.py, signal wiring
and file loading in main_window_actions.py, pane/dock construction in
main_window_layout.py.
"""
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QApplication,
    QFileDialog,
)
from logbook import Logger
import build123d as bd

from .theme import apply_theme as apply_app_theme
from . import __version__
from .automations import AutomationStore
from .plugins import PluginStore
from .utils import (
    open_url,
    about_dialog,
    check_gtihub_for_updates,
)
from .mixins import MainMixin
from .icons import icon
from .app_tray import install_tray
from pyqtgraph.parametertree import Parameter
from .preferences import PreferencesWidget
from . import main_window_menus as menus_mod
from . import main_window_actions as actions_mod
from . import main_window_layout as layout_mod
from . import main_window_tasks as tasks_mod
from . import main_window_theme as theme_mod
from . import main_window_diagnostics as diagnostics_mod
from . import main_window_model_status as model_status_mod
from . import object_tree_compact as tree_compact
from .main_window_layout import DockSeparatorStyle  # re-exported for compatibility

__all__ = ["MainWindow", "DockSeparatorStyle"]


class MainWindow(QMainWindow, MainMixin):

    name = "NovaDes"
    org = "NovaDes"

    preferences = Parameter.create(
        name="Preferences",
        title="常规设置",
        children=[
            {
                "name": "Light/Dark Theme",
                "title": "界面明暗主题",
                "type": "list",
                "value": "Dark",
                "values": ["Dark", "Light"],
            },
        ],
    )

    def __init__(self, parent=None, filename=None):
        super(MainWindow, self).__init__(parent)
        MainMixin.__init__(self)

        self.setWindowIcon(icon("app"))
        self.tray_icon = install_tray(self)

        # Apply the saved theme before actions/icons are created, so icons are
        # coloured for the right theme from the start.
        self._theme_name = None
        startup_theme = self.settings.value("ui/theme", "Dark")
        apply_app_theme(QApplication.instance(), startup_theme)

        # Page stores exist before the layout so the page host can bind them.
        self.automation_store = AutomationStore()
        self.plugin_store = PluginStore()

        self._build_layout()

        self.prepare_panes()
        menus_mod.prepare_toolbar(self)
        menus_mod.prepare_menubar(self)
        self.prepare_statusbar()
        actions_mod.prepare_actions(self)

        self.components["object_tree"].addLines()
        tree_compact.install(self)
        self.setup_logging()

        # React to top-level preference changes (e.g. theme switches)
        self.preferences.sigTreeStateChanged.connect(self.preferencesChanged)

        self.restorePreferences()
        self.restoreWindow()
        self.restoreComponentState()
        diagnostics_mod.restore_advanced_mode(self)

        if filename:
            self.load_script_file(filename)
        else:
            # The default workspace starts blank: no restored task, no sample
            # model and no stale editor file from the previous session.
            tasks_mod.blank_workspace(self)

        # Apply the theme to every component (icons, editor colours, console).
        self.apply_theme(self.preferences["Light/Dark Theme"])

        try:
            import pyi_splash

            pyi_splash.close()
        except ImportError:
            pass

    # --- Layout ---
    def _build_layout(self):
        layout_mod.build_layout(self)

    def prepare_panes(self):
        layout_mod.prepare_panes(self)

    def prepare_statusbar(self):
        menus_mod.prepare_statusbar(self)

    # --- Theme ---
    def apply_theme(self, theme_name):
        """Applies the app theme and refreshes per-widget colours/icons."""
        theme_mod.apply_theme(self, theme_name)

    def preferencesChanged(self, param, changes):
        theme_name = self.preferences["Light/Dark Theme"]
        if theme_name != self._theme_name:
            self.apply_theme(theme_name)

    # --- Panel toggles ---
    def toggle_task_sidebar(self):
        self.area_left.toggle_collapse()

    def toggle_ai_panel(self):
        self.area_bottom_right.toggle_collapse()

    def focus_mode(self):
        for panel in (self.area_left, self.area_bottom_right):
            if not panel.is_collapsed:
                panel.toggle_collapse()

    def toggle_advanced_mode(self, checked):
        diagnostics_mod.set_advanced_mode(self, checked)

    def dock_editor_left(self):
        layout_mod.dock_editor(self, Qt.LeftDockWidgetArea)

    def dock_editor_bottom(self):
        layout_mod.dock_editor(self, Qt.BottomDockWidgetArea)

    # --- Persistence ---
    def saveWindow(self):
        layout_mod.save_window_state(self)

    def restoreWindow(self):
        layout_mod.restore_window_state(self)

    def closeEvent(self, event):
        if self.tray_icon is not None:
            self.tray_icon.hide()
        self.page_host.shutdown()
        self.area_bottom_right.shutdown()
        self.area_left.save_active_snapshot()
        self.saveWindow()
        self.savePreferences()
        self.saveComponentState()
        super(MainWindow, self).closeEvent(event)

    def new_task(self):
        return tasks_mod.new_task(self)

    def refresh_new_task_state(self, *_args):
        tasks_mod.refresh_new_task_state(self)

    # --- Rendering / files ---
    def render_code(self, code, path=None):
        actions_mod.render_code(self, code, path)

    def open_file_dialog(self):
        fn, _ = QFileDialog.getOpenFileName(
            self, "打开文件",
            filter="支持的文件 (*.py *.step *.stp *.stl);;Python 脚本 (*.py);;CAD 模型 (*.step *.stp *.stl)",
        )
        if fn:
            self.load_script_file(fn)

    def load_script_file(self, filename):
        actions_mod.load_script_file(self, filename)

    def fill_dummy(self):
        self.render_code(
            "from build123d import *\n\n"
            "with BuildPart() as example:\n"
            "    Box(3, 3, 0.5)\n"
            "    fillet(example.edges().filter_by(Axis.Z), radius=0.125)\n\n"
            "show_object(example)\n"
        )
        editor = self.components.get("editor")
        if editor is not None:
            editor.reset_modified()

    def setup_logging(self):
        self._logger = Logger(self.name)
        log_view = self.components.get("log")
        if log_view is not None and hasattr(log_view, "handler"):
            try:
                log_view.handler.push_application()
            except Exception:
                pass

        def handle_exception(exc_type, exc_value, exc_traceback):
            if issubclass(exc_type, KeyboardInterrupt):
                sys.__excepthook__(exc_type, exc_value, exc_traceback)
                return
            self._logger.error(
                "Uncaught exception occurred",
                exc_info=(exc_type, exc_value, exc_traceback),
            )

        sys.excepthook = handle_exception

    def edit_preferences(self):
        prefs = PreferencesWidget(self, self.components)
        prefs.exec_()

    def about(self):
        about_dialog(
            self,
            f"关于 {self.name}",
            f"NovaDes - 3D CAD 参数化建模软件（内核：build123d）\n版本: {__version__}\n官方文档: https://build123d.readthedocs.io/",
        )

    def check_for_cq_updates(self):
        check_gtihub_for_updates(self, bd, github_org="gumyr", github_proj="build123d")

    def documentation(self):
        open_url("https://build123d.readthedocs.io/")

    def cq_documentation(self):
        open_url("https://build123d.readthedocs.io/")

    def handle_filename_change(self, fname):
        new_title = fname if fname else "*"
        self.setWindowTitle(f"{self.name}: {new_title}")

    def update_statusbar(self, status_text):
        self.status_label.setText(status_text or "就绪")

    def update_model_status(self, status):
        model_status_mod.update(self, status)

    def refresh_model_status(self):
        model_status_mod.refresh(self)

    def _upload_model(self):
        """Uploads models to an online service for manufacturing/analysis."""
        actions_mod.upload_model(self)


if __name__ == "__main__":
    pass
