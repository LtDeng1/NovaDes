# -*- coding: utf-8 -*-
"""「思考强度」 heading + discrete slider, shared by the two composer popups.

ZCode renders this block twice — inside the model menu and in the thinking
picker — with the same heading, value and slider, so NovaDes keeps one widget
instead of two near-copies.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..agent.reasoning import label_for
from .ai_thought_slider import ThoughtSlider


class EffortSection(QWidget):
    """「思考强度 中」 heading plus the discrete slider, as one block."""

    levelChanged = Signal(str)

    def __init__(self, parent=None):
        super(EffortSection, self).__init__(parent)
        self.setObjectName("model_menu_effort")
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 6, 8, 6)
        column.setSpacing(4)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(6)
        self.label = QLabel("思考强度", self)
        self.label.setObjectName("model_menu_effort_label")
        head.addWidget(self.label)
        self.value = QLabel("", self)
        self.value.setObjectName("model_menu_effort_value")
        head.addWidget(self.value)
        head.addStretch(1)
        column.addLayout(head)

        self.slider = ThoughtSlider(self)
        self.slider.levelChanged.connect(self._on_level)
        column.addWidget(self.slider)

    # ------------------------------------------------------------------
    def set_levels(self, levels, value: str) -> None:
        levels = [str(level) for level in (levels or [])]
        self.setVisible(bool(levels))
        if not levels:
            return
        self.slider.set_levels(levels, value)
        self.value.setText(label_for(self.slider.value()))
        # One stop is a fixed setting: ZCode renders the heading alone, since a
        # disabled slider would suggest a range the endpoint does not offer.
        self.slider.setVisible(len(levels) > 1)

    def set_level(self, value: str) -> None:
        self.slider.set_value(value)
        self.value.setText(label_for(value))

    def levels(self):
        return self.slider.levels()

    def level(self) -> str:
        return self.slider.value()

    def _on_level(self, level: str) -> None:
        self.value.setText(label_for(level))
        self.levelChanged.emit(level)

    def apply_theme(self, theme_name: str) -> None:
        self.slider.apply_theme(theme_name)


__all__ = ["EffortSection"]
