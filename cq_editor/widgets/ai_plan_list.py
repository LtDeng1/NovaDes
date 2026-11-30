# -*- coding: utf-8 -*-
"""Step list shared by the plan panel and the ``update_plan`` tool row.

ZCode draws the same three-state list in both places (``TodoPanel`` and
``renderers/todo.tsx``): a check for done, an arrow for the running step and a
hollow circle for what is still pending.  NovaDes keeps one widget so the two
surfaces cannot drift apart.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
import qtawesome as qta

from ..theme import tokens_for

_STATUS_ICON = {
    "completed": "fa5s.check-circle",
    "in_progress": "fa5s.arrow-right",
    "pending": "fa5s.circle-notch",
}


def step_icon(status, tokens):
    """Returns the glyph and colour for one plan status."""
    if status == "completed":
        return _STATUS_ICON["completed"], tokens["success"]
    if status == "in_progress":
        return _STATUS_ICON["in_progress"], tokens["text"]
    return _STATUS_ICON["pending"], tokens["text_disabled"]


class PlanStepList(QWidget):
    """Vertical list of plan steps; rebuilds its rows on ``set_steps``."""

    def __init__(self, parent=None):
        super(PlanStepList, self).__init__(parent)
        self.setObjectName("chat_plan_list")
        self._theme = "Dark"
        self._steps = []
        self._rows = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    # ------------------------------------------------------------------
    def set_steps(self, steps):
        self._steps = list(steps or [])
        self._rebuild()

    def steps(self):
        return list(self._steps)

    def _rebuild(self):
        for row in self._rows:
            self._layout.removeWidget(row)
            row.deleteLater()
        self._rows = []
        for step in self._steps:
            row = self._build_row(step)
            self._layout.addWidget(row)
            self._rows.append(row)

    def _build_row(self, step):
        row = QWidget(self)
        row.setObjectName("chat_plan_row")
        row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(8)

        icon = QLabel(row)
        icon.setObjectName("chat_plan_icon")
        icon.setFixedSize(14, 14)
        name, colour = step_icon(getattr(step, "status", "pending"), tokens_for(self._theme))
        icon.setPixmap(qta.icon(name, color=colour).pixmap(12, 12))
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)

        label = QLabel(getattr(step, "title", ""), row)
        label.setObjectName("chat_plan_text")
        label.setWordWrap(True)
        label.setProperty("status", getattr(step, "status", "pending"))
        label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        layout.addWidget(label, stretch=1)
        return row

    def apply_theme(self, theme_name):
        self._theme = theme_name
        self._rebuild()


__all__ = ["PlanStepList", "step_icon"]
