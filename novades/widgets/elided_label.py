# -*- coding: utf-8 -*-
"""Single-line label that elides with an ellipsis instead of clipping."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel


class ElidedLabel(QLabel):
    """Keeps the full text for tooltips while painting an elided version."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full_text = ""
        self.setText(text)

    def setText(self, text):
        self._full_text = str(text)
        self.setToolTip(self._full_text)
        self._relayout()

    def full_text(self):
        return self._full_text

    def minimumSizeHint(self):  # noqa: N802 - Qt override
        # A QLabel's minimum is the full text width, which would squeeze the
        # status label in a tool row. Allow elision down to a few characters.
        hint = super().minimumSizeHint()
        hint.setWidth(self.fontMetrics().averageCharWidth() * 3)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self):
        width = max(0, self.width())
        elided = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, width
        )
        super().setText(elided)
