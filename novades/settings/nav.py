# -*- coding: utf-8 -*-
"""ZCode-style settings navigation: back, search and grouped section rows."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import current_theme, tokens_for
from .model import GROUPS, sections_for_group


class SettingsNav(QWidget):
    """Left rail of the settings dialog."""

    sectionSelected = Signal(str)
    backRequested = Signal()

    def __init__(self, sections, parent=None):
        super(SettingsNav, self).__init__(parent)
        self.setObjectName("settings_aside")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(252)
        self._sections = list(sections)
        self._rows = {}
        self._groups = []
        self._theme = current_theme()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

        self.back_btn = QToolButton(self)
        self.back_btn.setObjectName("settings_back")
        self.back_btn.setFixedHeight(32)
        self.back_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.back_btn.setIconSize(QSize(15, 15))
        self.back_btn.setText("返回工作区")
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.clicked.connect(self.backRequested)
        outer.addWidget(self.back_btn)

        self.search_edit = QLineEdit(self)
        self.search_edit.setObjectName("settings_search")
        self.search_edit.setPlaceholderText("搜索设置…")
        self.search_edit.setFixedHeight(32)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter)
        self._search_action = self.search_edit.addAction(
            qta.icon("fa5s.search", color=tokens_for(self._theme)["text_muted"]),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        outer.addWidget(self.search_edit)

        scroll = QScrollArea(self)
        scroll.setObjectName("settings_nav_scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget(scroll)
        host.setObjectName("settings_nav_host")
        self._nav_layout = QVBoxLayout(host)
        self._nav_layout.setContentsMargins(0, 6, 0, 6)
        self._nav_layout.setSpacing(4)
        scroll.setWidget(host)
        outer.addWidget(scroll, 1)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._build_rows(host)
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    def _build_rows(self, host):
        for group_key, group_title in GROUPS:
            sections = sections_for_group(self._sections, group_key)
            if not sections:
                continue
            label = QLabel(group_title, host)
            label.setObjectName("settings_nav_group")
            self._nav_layout.addWidget(label)

            rows = []
            for section in sections:
                row = QPushButton(section.title, host)
                row.setObjectName("settings_nav_row")
                row.setCheckable(True)
                row.setFixedHeight(32)
                row.setCursor(Qt.CursorShape.PointingHandCursor)
                row.setIconSize(QSize(15, 15))
                row.setProperty("sectionKey", section.key)
                row.clicked.connect(
                    lambda _checked=False, key=section.key: self.sectionSelected.emit(key)
                )
                row.toggled.connect(lambda _checked: self._recolor_rows())
                self._group.addButton(row)
                self._nav_layout.addWidget(row)
                self._rows[section.key] = row
                rows.append((section, row))
            self._groups.append((label, rows))
            self._nav_layout.addSpacing(8)
        self._nav_layout.addStretch(1)

    def _recolor_rows(self):
        tokens = tokens_for(self._theme)
        for section in self._sections:
            row = self._rows.get(section.key)
            if row is None:
                continue
            color = tokens["text"] if row.isChecked() else tokens["text_muted"]
            row.setIcon(qta.icon(section.icon, color=color))

    def _filter(self, text):
        needle = (text or "").strip()
        first_match = None
        for label, rows in self._groups:
            any_visible = False
            for section, row in rows:
                match = not needle or section.matches(needle)
                row.setVisible(match)
                if match:
                    any_visible = True
                    if first_match is None:
                        first_match = section.key
            label.setVisible(any_visible)
        if needle and first_match:
            self.select(first_match)

    def select(self, key, emit=True):
        row = self._rows.get(key)
        if row is None:
            return
        blocked = row.blockSignals(True)
        row.setChecked(True)
        row.blockSignals(blocked)
        self._recolor_rows()
        if emit:
            self.sectionSelected.emit(key)

    def section_keys(self):
        return list(self._rows)

    def set_query(self, text):
        self.search_edit.setText(text)

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.back_btn.setIcon(qta.icon("fa5s.arrow-left", color=tokens["text_secondary"]))
        self.search_edit.removeAction(self._search_action)
        self._search_action = self.search_edit.addAction(
            qta.icon("fa5s.search", color=tokens["text_muted"]),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self._recolor_rows()
