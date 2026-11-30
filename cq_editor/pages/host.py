# -*- coding: utf-8 -*-
"""Page host: swaps the workspace column for a full page and back.

ZCode opens automations and the plugin/skills page in place of the main view
while keeping the sidebar.  NovaDes does the same: the workspace column is a
stacked widget whose second page is this host, so the canvas, toolbar and
docks are left untouched underneath.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from ..automations import AutomationStore
from ..plugins import PluginStore
from ..plugins.workspace_app import WorkspaceApps
from .automations_page import AutomationsPage
from .automation_runner import AutomationRunner
from .plugin_market_page import PluginMarketPage
from .shell import PageShell

PAGE_AUTOMATIONS = "automations"
PAGE_PLUGINS = "plugins"


class PageHost(QWidget):
    """Owns both pages; the workspace column shows it while a page is open."""

    pageChanged = Signal(object)  # page key or None

    def __init__(self, main_window, parent=None, controller=None):
        super(PageHost, self).__init__(parent)
        self.main_window = main_window
        self.setObjectName("page_host")
        self._current = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.stack = QStackedWidget(self)
        layout.addWidget(self.stack)

        self.shells = {}
        self.pages = {}
        self._build_pages()
        self.automation_runner = None
        if controller is None:
            panel = getattr(main_window, "area_bottom_right", None)
            controller = getattr(getattr(panel, "presenter", None), "controller", None)
        if controller is not None:
            self.bind_automation_controller(controller)

    def bind_automation_controller(self, controller):
        """Attach (or replace) the Agent controller used by AutomationRunner."""
        if self.automation_runner is not None:
            self.automation_runner.shutdown()
            self.automation_runner = None
        if controller is not None:
            self.automation_runner = AutomationRunner(
                self, self.automations_page.store, controller
            )

    # ------------------------------------------------------------------
    def _build_pages(self):
        automations_shell = PageShell("自动化", self)
        self.automations_page = AutomationsPage(
            self._automation_store(), self._workspaces(), automations_shell.content
        )
        automations_shell.add_widget(self.automations_page)
        self._register(PAGE_AUTOMATIONS, automations_shell, self.automations_page)

        plugins_shell = PageShell("插件技能", self)
        self.plugin_page = PluginMarketPage(
            self._plugin_store(), plugins_shell.content, self._workspace_root
        )
        self.workspace_apps = WorkspaceApps(self.main_window, self.plugin_page.store)
        plugins_shell.add_widget(self.plugin_page)
        self._register(PAGE_PLUGINS, plugins_shell, self.plugin_page)

        self.automations_page.openSessionRequested.connect(self._create_via_chat)
        self.automations_page.runRequested.connect(self._run_automation)
        self.automations_page.statusMessage.connect(self._notify)
        self.plugin_page.statusMessage.connect(self._notify)
        self.plugin_page.appRequested.connect(self._open_workspace_app)
        self.plugin_page.catalogChanged.connect(self.workspace_apps.sync)
        # A workspace app (e.g. the robot preview) is a view pane of the
        # plugin, not part of the task's model: activating another task must
        # not dismiss the dock.  Its bundled sample steps aside when the new
        # model renders, and its links are released by the tree's signal.
        for key, page in self.pages.items():
            page.crumbChanged.connect(
                lambda text, k=key: self._set_crumb(k, text)
            )

    def _set_crumb(self, key, text):
        shell = self.shells.get(key)
        if shell is not None:
            shell.set_crumb(text)

    def _register(self, key, shell, page):
        shell.backRequested.connect(self.close_page)
        self.shells[key] = shell
        self.pages[key] = page
        self.stack.addWidget(shell)

    def _automation_store(self):
        store = getattr(self.main_window, "automation_store", None)
        return store or AutomationStore()

    def _plugin_store(self):
        store = getattr(self.main_window, "plugin_store", None)
        return store or PluginStore()

    def _workspace_root(self):
        """The workspace the agent uses, so the skill list shows its skills.

        The assistant panel already resolves it (selected project, then the
        editor's folder, then the default workspace); reuse that so the list
        matches what ``load_skill`` will read.
        """
        panel = getattr(self.main_window, "area_bottom_right", None)
        getter = getattr(panel, "workspace_root", None)
        if not callable(getter):
            return ""
        try:
            return str(getter() or "")
        except (AttributeError, OSError, TypeError, ValueError):
            return ""

    def _workspaces(self):
        sidebar = getattr(self.main_window, "area_left", None)
        store = getattr(sidebar, "project_store", None) if sidebar else None
        return list(store.projects) if store is not None else []

    # ------------------------------------------------------------------
    # Open / close
    # ------------------------------------------------------------------
    @property
    def current_page(self):
        return self._current

    def open_page(self, key):
        shell = self.shells.get(key)
        if shell is None:
            return False
        if self._current == key:
            return True
        page = self.pages[key]
        if key == PAGE_AUTOMATIONS:
            page.set_workspaces(self._workspaces())
            page.reload()
        else:
            page.reload()
        shell.set_crumb("")
        shell.scroll_to_top()
        self.stack.setCurrentWidget(shell)
        self._current = key
        self._show_host()
        self.pageChanged.emit(key)
        return True

    def close_page(self):
        if self._current is None:
            return False
        self._current = None
        self._hide_host()
        self.pageChanged.emit(None)
        return True

    def toggle_page(self, key):
        if self._current == key:
            return self.close_page()
        return self.open_page(key)

    def _show_host(self):
        stack = getattr(self.main_window, "workspace_stack", None)
        if stack is not None:
            stack.setCurrentWidget(self)

    def _hide_host(self):
        stack = getattr(self.main_window, "workspace_stack", None)
        if stack is not None:
            area = getattr(self.main_window, "area_top_right", None)
            if area is not None:
                stack.setCurrentWidget(area)

    # ------------------------------------------------------------------
    # Page actions that need the rest of the app
    # ------------------------------------------------------------------
    def _open_workspace_app(self, plugin_id):
        try:
            self.workspace_apps.open(plugin_id)
        except (OSError, ValueError, RuntimeError) as exc:
            self._notify(str(exc))
        else:
            self.close_page()

    def _notify(self, text):
        status = getattr(self.main_window, "status_label", None)
        if status is not None:
            status.setText(text)

    def _create_via_chat(self, prompt):
        self.close_page()
        panel = getattr(self.main_window, "area_bottom_right", None)
        focus = getattr(panel, "focus_prompt", None)
        if callable(focus):
            focus(prompt)

    def _run_automation(self, record):
        if self.automation_runner is None:
            self._notify("AI 助手尚未就绪，无法运行定时任务。")
            return
        self.automation_runner.submit(record)

    def shutdown(self):
        self.workspace_apps.close()
        if self.automation_runner is not None:
            self.automation_runner.shutdown()
