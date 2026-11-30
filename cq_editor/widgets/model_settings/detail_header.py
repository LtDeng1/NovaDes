# -*- coding: utf-8 -*-
"""Header strip of the provider detail pane.

ZCode's inline-editable provider card starts with the 20px logo, the provider
name that turns into an editor on rename, the enable switch and a ⋯ menu
(重命名 / 删除).  Splitting it out keeps ``detail.py`` under the line budget
while leaving the pane's signals unchanged.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QToolButton,
    QWidget,
)
import qtawesome as qta

from ...theme import tokens_for
from .controls import ProfileLogo, ProviderHeaderName, SwitchToggle


class DetailHeader(QWidget):
    """Logo, name (inline rename), enable switch and the ⋯ menu."""

    renamed = Signal(str)
    deleteRequested = Signal()
    enabledChanged = Signal(bool)

    def __init__(self, parent=None):
        super(DetailHeader, self).__init__(parent)
        self.setObjectName("model_detail_header")
        self._theme = "Dark"
        self._profile = None
        self._editing_name = False

        header = QHBoxLayout(self)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.logo = ProfileLogo(20, self)
        header.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignVCenter)

        self.name = ProviderHeaderName("", self)
        header.addWidget(self.name, 1)
        self.name_edit = QLineEdit(self)
        self.name_edit.setObjectName("model_detail_name_edit")
        self.name_edit.setFixedHeight(28)
        self.name_edit.hide()
        header.addWidget(self.name_edit, 1)
        self.name_edit.editingFinished.connect(self.commit_name)

        self.enabled_switch = SwitchToggle(self)
        self.enabled_switch.toggled.connect(self._on_enabled)
        header.addWidget(self.enabled_switch, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_more = QToolButton(self)
        self.btn_more.setObjectName("model_more_button")
        self.btn_more.setFixedSize(26, 26)
        self.btn_more.setIconSize(QSize(14, 14))
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.setToolTip("更多操作")
        self.btn_more.clicked.connect(self._show_more)
        header.addWidget(self.btn_more, 0, Qt.AlignmentFlag.AlignVCenter)

    # ------------------------------------------------------------------
    def set_profile(self, profile) -> None:
        self._profile = profile
        self._editing_name = False
        self.name_edit.hide()
        self.name.show()
        if profile is None:
            self.setEnabled(False)
            return
        self.setEnabled(True)
        self.logo.set_profile(profile)
        self.name.setText(profile.name)
        self.name.setToolTip(profile.name)
        blocked = self.enabled_switch.blockSignals(True)
        self.enabled_switch.setChecked(profile.enabled)
        self.enabled_switch.blockSignals(blocked)

    def profile(self):
        return self._profile

    def commit_pending(self) -> None:
        if self._editing_name:
            self.commit_name()

    def begin_rename(self) -> None:
        if self._profile is None:
            return
        self._editing_name = True
        self.name_edit.setText(self._profile.name)
        self.name.hide()
        self.name_edit.show()
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    def commit_name(self) -> None:
        if not self._editing_name:
            return
        self._editing_name = False
        value = self.name_edit.text().strip()
        self.name_edit.hide()
        self.name.show()
        if self._profile is not None and value and value != self._profile.name:
            self.renamed.emit(value)

    # ------------------------------------------------------------------
    def _on_enabled(self, checked: bool) -> None:
        if self._profile is not None and bool(checked) != self._profile.enabled:
            self.enabledChanged.emit(bool(checked))

    def _show_more(self) -> None:
        if self._profile is None:
            return
        tokens = tokens_for(self._theme)
        menu = QMenu(self)
        rename = menu.addAction(
            qta.icon("fa5s.pen", color=tokens["text_secondary"]), "重命名"
        )
        delete = None
        if not self._profile.is_preset:
            menu.addSeparator()
            delete = menu.addAction(
                qta.icon("fa5s.trash-alt", color=tokens["danger"]), "删除供应商"
            )
        chosen = menu.exec(self.btn_more.mapToGlobal(self.btn_more.rect().bottomLeft()))
        if chosen is rename:
            self.begin_rename()
        elif delete is not None and chosen is delete:
            self.deleteRequested.emit()

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.logo.apply_theme(theme_name)
        self.btn_more.setIcon(qta.icon("fa5s.ellipsis-h", color=tokens["text_secondary"]))
        self.enabled_switch.apply_theme(theme_name)


__all__ = ["DetailHeader"]