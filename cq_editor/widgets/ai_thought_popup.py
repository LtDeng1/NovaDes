# -*- coding: utf-8 -*-
"""The level picker opened by the composer's thinking chip.

ZCode's ``ThoughtLevelCycleControl`` opens a select of the provider's thinking
levels above the chip.  NovaDes opens the same ``EffortSection`` the model menu
uses, so both entry points share one interaction and one visual language.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QVBoxLayout

from .ai_effort_section import EffortSection

WIDTH = 208


class ThoughtPopup(QFrame):
    """「思考强度」 heading + discrete slider, opened above the chip."""

    levelChanged = Signal(str)

    def __init__(self, levels, value, parent=None):
        super(ThoughtPopup, self).__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("model_menu_popup")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(WIDTH)

        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 6)
        column.setSpacing(0)
        self.effort = EffortSection(self)
        self.effort.levelChanged.connect(self.levelChanged.emit)
        column.addWidget(self.effort)
        self.effort.set_levels(levels, value)

    def set_levels(self, levels, value: str) -> None:
        self.effort.set_levels(levels, value)

    def set_level(self, value: str) -> None:
        self.effort.set_level(value)

    def show_at(self, button) -> None:
        """Opens above the chip, clamped to the screen edges."""
        self.adjustSize()
        anchor = button.mapToGlobal(button.rect().topLeft())
        screen = button.screen().availableGeometry()
        x = min(max(screen.left() + 8, anchor.x()), screen.right() - self.width() - 8)
        y = max(screen.top() + 8, anchor.y() - self.height() - 6)
        self.move(x, y)
        self.show()

    def apply_theme(self, theme_name: str) -> None:
        self.effort.apply_theme(theme_name)


__all__ = ["ThoughtPopup", "WIDTH"]