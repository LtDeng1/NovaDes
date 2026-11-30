# -*- coding: utf-8 -*-
"""ZCode-style settings dialog: left nav rail and a breadcrumb content pane."""

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import current_theme, tokens_for
from .model import build_sections
from .nav import SettingsNav
from .rows import SettingsPage


class SettingsDialog(QDialog):
    """Settings shell; values apply live, exactly like ZCode's settings page."""

    def __init__(self, parent=None, components=None):
        super(SettingsDialog, self).__init__(parent)
        self.setObjectName("settings_dialog")
        self.setWindowTitle("设置")
        self.setModal(True)
        self.resize(1040, 700)
        self.setMinimumSize(880, 560)

        self._theme = current_theme()
        self.sections = build_sections(parent, components)
        self.pages = {}

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.nav = SettingsNav(self.sections, self)
        self.nav.sectionSelected.connect(self.show_section)
        self.nav.backRequested.connect(self.reject)
        self.nav.search_edit.textChanged.connect(self._highlight_current)
        outer.addWidget(self.nav)

        self.content = QWidget(self)
        self.content.setObjectName("settings_content")
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        self.header_bar = QWidget(self.content)
        self.header_bar.setObjectName("settings_header")
        self.header_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.header_bar.setFixedHeight(48)
        header = QHBoxLayout(self.header_bar)
        header.setContentsMargins(24, 0, 24, 0)
        header.setSpacing(6)

        crumb = QLabel("设置", self.header_bar)
        crumb.setObjectName("settings_breadcrumb")
        header.addWidget(crumb)
        self.chevron = QLabel(self.header_bar)
        self.chevron.setObjectName("settings_breadcrumb")
        header.addWidget(self.chevron)
        self.crumb_current = QLabel("", self.header_bar)
        self.crumb_current.setObjectName("settings_breadcrumb_current")
        header.addWidget(self.crumb_current)
        header.addStretch(1)
        content_layout.addWidget(self.header_bar)

        self.stack = QStackedWidget(self.content)
        for section in self.sections:
            page = SettingsPage(section, parent, self.stack)
            self.pages[section.key] = page
            self.stack.addWidget(page)
        content_layout.addWidget(self.stack, 1)
        outer.addWidget(self.content, 1)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(0)
        self._refresh_timer.timeout.connect(self._apply_current_theme)

        if self.sections:
            self.show_section(self.sections[0].key)
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    @property
    def current_section_key(self):
        page = self.stack.currentWidget()
        return page.section.key if page is not None else ""

    def show_section(self, key):
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        self.crumb_current.setText(page.section.title)
        self.nav.select(key, emit=False)
        page.highlight(self.nav.search_edit.text())

    def _highlight_current(self, text):
        page = self.stack.currentWidget()
        if page is not None:
            page.highlight(text)

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.chevron.setPixmap(
            qta.icon("fa5s.chevron-right", color=tokens["text_muted"]).pixmap(10, 10)
        )
        self.nav.apply_theme(theme_name)
        for page in self.pages.values():
            page.apply_theme(theme_name)

    def _apply_current_theme(self):
        theme = current_theme()
        if theme != self._theme:
            self.apply_theme(theme)

    def changeEvent(self, event):  # noqa: N802 - Qt override
        if event.type() == QEvent.Type.StyleChange:
            # ``apply_theme`` updates the module-level current theme after the
            # stylesheet swap, so check on the next event-loop turn.
            self._refresh_timer.start()
        super(SettingsDialog, self).changeEvent(event)
