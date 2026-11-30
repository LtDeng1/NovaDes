# -*- coding: utf-8 -*-
"""Read-only list of the skills the agent loads for the current workspace.

Skills are Markdown files, not plugins: nothing is installed or enabled
here.  This tab shows what the agent will see, which layer each skill comes
from and where the file is, so a user can tell a workspace skill from a
built-in one and know which folder to add a new skill to.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..agent.skills import SkillCatalog
from .primitives import EmptyState, PillButton, label
from .skill_rows import SCOPES, RootsPanel, SkillRow


class SkillListPage(QWidget):
    """Lists the agent's skills for one workspace; call ``reload`` when shown."""

    statusMessage = Signal(str)

    def __init__(self, workspace_provider, parent=None):
        super(SkillListPage, self).__init__(parent)
        self.setObjectName("skill_list_page")
        self._workspace_provider = workspace_provider
        self.scope = ""
        self.query = ""
        self._rows = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        self.desc_label = label("", "page_description", self)
        self.desc_label.setWordWrap(True)
        layout.addWidget(self.desc_label)
        layout.addLayout(self._build_filters())

        self.rows_host = QWidget(self)
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        layout.addWidget(self.rows_host)

        self.empty_state = EmptyState("没有匹配的技能", self, height=110)
        layout.addWidget(self.empty_state)

        self.roots_panel = RootsPanel(self)
        layout.addWidget(self.roots_panel)
        layout.addStretch(1)
        self.reload()

    def _build_filters(self):
        filters = QHBoxLayout()
        filters.setContentsMargins(0, 0, 0, 0)
        filters.setSpacing(6)
        self.scope_buttons = []
        for key, text in (("", "全部"),) + SCOPES:
            button = PillButton(text, self, small=True)
            button.clicked.connect(
                lambda _checked=False, k=key: self._set_scope(k)
            )
            filters.addWidget(button)
            self.scope_buttons.append((key, button))
        filters.addStretch(1)
        self.search_edit = QLineEdit(self)
        self.search_edit.setObjectName("page_search")
        self.search_edit.setPlaceholderText("搜索技能…")
        self.search_edit.setFixedHeight(28)
        self.search_edit.setFixedWidth(240)
        self.search_edit.textChanged.connect(self._on_search)
        filters.addWidget(self.search_edit)
        return filters

    # ------------------------------------------------------------------
    def workspace(self) -> Path:
        try:
            return Path(str(self._workspace_provider() or "")).expanduser()
        except (OSError, TypeError, ValueError):
            return Path("")

    def _set_scope(self, key):
        self.scope = key
        self.reload()

    def _on_search(self, text):
        self.query = (text or "").strip().lower()
        self.reload()

    def reload(self):
        """Re-reads the skill files; call whenever the page is shown."""
        workspace = self.workspace()
        self.roots_panel.show_roots(workspace)
        catalog = SkillCatalog(str(workspace))
        for row in self._rows:
            self.rows_layout.removeWidget(row)
            row.hide()
            row.setParent(None)
            row.deleteLater()
        self._rows = [
            SkillRow(item, self.rows_host)
            for item in catalog.metadata()
            if self._visible(item)
        ]
        for row in self._rows:
            self.rows_layout.addWidget(row)
        for key, button in self.scope_buttons:
            button.setChecked(key == self.scope)
        self.empty_state.setVisible(not self._rows)
        self.rows_host.setVisible(bool(self._rows))
        self.desc_label.setText(
            "当前工作区可用 {} 个技能。技能是写给 AI 的操作说明，"
            "AI 在需要时用 load_skill 读取全文。".format(len(self._rows))
        )

    def _visible(self, item) -> bool:
        if self.scope and item.get("scope") != self.scope:
            return False
        if not self.query:
            return True
        haystack = " ".join(
            str(item.get(key) or "")
            for key in ("name", "title", "description")
        ).lower()
        return self.query in haystack

    def apply_theme(self, theme_name=None):
        return None


__all__ = ["SkillListPage"]
