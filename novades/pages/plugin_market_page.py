# -*- coding: utf-8 -*-
"""Plugin and skill page: tabs, title bar and the plugin list.

The page has two tabs.  「插件」 manages installable capability packs (the
plugin store); 「技能」 lists the Markdown instructions the agent loads.  They
share the page title only: skills are files, not plugins, and are never
installed or enabled here.
"""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import plugin_market_actions as actions
from .plugin_cards import PluginDetail
from .primitives import IconButton, PageButton, PillButton, label
from .plugin_market_list import SEGMENTS, PluginList
from .skill_list_page import SkillListPage

TABS = (("plugins", "插件"), ("skills", "技能"))
TITLE = "插件技能"


class PluginMarketPage(QWidget):
    """Plugin store, plugin detail and the agent's skill list in one page."""

    statusMessage = Signal(str)
    crumbChanged = Signal(str)  # breadcrumb suffix for the page header
    appRequested = Signal(str)
    catalogChanged = Signal()

    def __init__(self, store, parent=None, workspace_provider=None):
        super(PluginMarketPage, self).__init__(parent)
        self.setObjectName("plugin_market_page")
        self.store = store
        self.tab = "plugins"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addLayout(self._build_header())

        self.tabs = QStackedWidget(self)
        outer.addWidget(self.tabs, stretch=1)
        self._build_plugin_tab()
        self.skill_page = SkillListPage(
            workspace_provider or (lambda: ""), self
        )
        self.tabs.addWidget(self.skill_page)
        self.set_tab("plugins")

    def _build_header(self):
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        header.addWidget(label(TITLE, "page_title", self))
        self.tab_buttons = []
        for key, text in TABS:
            button = PillButton(text, self)
            button.clicked.connect(
                lambda _checked=False, k=key: self.set_tab(k)
            )
            header.addWidget(button)
            self.tab_buttons.append((key, button))
        header.addStretch(1)
        self.btn_refresh = IconButton("fa5s.sync-alt", "刷新", self)
        self.btn_refresh.clicked.connect(self.refresh)
        header.addWidget(self.btn_refresh)
        self.btn_sources = PageButton("插件源", "fa5s.store", parent=self)
        self.btn_sources.clicked.connect(lambda: actions.show_sources_menu(self))
        header.addWidget(self.btn_sources)
        self.btn_add_source = PageButton(
            "添加插件源", "fa5s.folder-plus", parent=self
        )
        self.btn_add_source.clicked.connect(lambda: actions.add_source(self))
        header.addWidget(self.btn_add_source)
        self.btn_manage = PageButton("已安装插件", parent=self)
        self.btn_manage.clicked.connect(lambda: actions.show_installed(self))
        header.addWidget(self.btn_manage)
        self.btn_import_solver = PageButton(
            "导入本地求解器", "fa5s.download", parent=self
        )
        self.btn_import_solver.setToolTip("把本机的 CalculiX 或 src2 变成插件并启用")
        self.btn_import_solver.clicked.connect(lambda: actions.import_solver(self))
        header.addWidget(self.btn_import_solver)
        return header

    def _build_plugin_tab(self):
        self.list = PluginList(self.store, self)
        self.detail_view = PluginDetail(self.store, self.tabs)
        self.detail_view.backRequested.connect(self.show_list)
        self.detail_view.changed.connect(self.catalogChanged.emit)
        self.detail_view.appRequested.connect(self.appRequested.emit)
        self.list.statusMessage.connect(self.statusMessage.emit)
        self.list.detailRequested.connect(
            lambda plugin_id: actions.open_detail(self, plugin_id)
        )
        self.list.changed.connect(self.catalogChanged.emit)
        # Kept as attributes: tests and the host page reach for them.
        self.list_view = self.list
        self.search_edit = self.list.search_edit
        self.segment_buttons = self.list.segment_buttons
        self.empty_state = self.list.empty_state
        self.detail_view.hide()
        # Both live in the stack: the detail view must be a page of it, or
        # setCurrentWidget(detail_view) has no effect.
        self.tabs.addWidget(self.list)
        self.tabs.addWidget(self.detail_view)

    # ------------------------------------------------------------------
    @property
    def _cards(self):
        """The plugin cards currently shown (tests and the detail flow)."""
        return self.list._cards

    def set_tab(self, key):
        """Shows one tab; the skill list re-reads its files each time."""
        if key == "skills":
            self._toggle_plugin_actions(False)
            self.skill_page.reload()
            self.tabs.setCurrentWidget(self.skill_page)
            self.crumbChanged.emit("技能")
        else:
            self._toggle_plugin_actions(True)
            self.tabs.setCurrentWidget(self.list)
            self.crumbChanged.emit("")
        self.tab = key
        for tab_key, button in self.tab_buttons:
            button.setChecked(tab_key == key)

    def _toggle_plugin_actions(self, visible):
        for widget in (
            self.btn_refresh, self.btn_sources,
            self.btn_add_source, self.btn_manage, self.btn_import_solver,
        ):
            widget.setVisible(visible)

    def show_detail(self, record):
        self.detail_view.set_record(record)
        self.tabs.setCurrentWidget(self.detail_view)
        self.crumbChanged.emit(record.name)

    def show_list(self):
        self.tabs.setCurrentWidget(self.list)
        self.crumbChanged.emit("")
        self.list.reload()

    def refresh(self):
        self.store.refresh()
        if self.tab == "skills":
            self.skill_page.reload()
            self.statusMessage.emit("技能列表已刷新。")
        else:
            self.list.reload()
            self.statusMessage.emit("插件目录已刷新。")

    def reload(self):
        if self.tab == "skills":
            self.skill_page.reload()
        else:
            self.list.reload()

    def set_segment(self, key):
        self.set_tab("plugins")
        self.list.set_segment(key)

    def clear_search(self):
        self.list.search_edit.clear()

    def apply_theme(self, theme_name=None):
        self.detail_view.apply_theme(theme_name)


__all__ = ["PluginMarketPage", "SEGMENTS", "TITLE"]
