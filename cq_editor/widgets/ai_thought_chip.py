# -*- coding: utf-8 -*-
"""The composer's thinking-level chip.

ZCode's ``ThoughtLevelCycleControl`` is a brain glyph, a 4px vertical meter
that fills from the bottom with the *success* colour, the level label and a
chevron.  NovaDes composes the glyph and the meter into one icon so the chip
can stay a plain ``QPushButton`` and inherit the composer's ``ai_chip`` styling.

The chip never stores the catalogue: ``set_levels`` hands it the profile's
ordered levels and the current value, and ``progress`` (``agent/reasoning``)
decides how much of the meter is filled — the "off" level fills nothing.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QPushButton
import qtawesome as qta

from ..agent.reasoning import label_for, normalize, progress
from ..theme import tokens_for

# Composed at 2x so the 14px glyph and the 3px meter stay crisp on HiDPI.
_ICON_W = 20
_ICON_H = 14
_SCALE = 2


class ThoughtChip(QPushButton):
    """「思考：中」 chip: brain + vertical meter + level label."""

    def __init__(self, parent=None):
        super(ThoughtChip, self).__init__(parent)
        self.setObjectName("ai_chip")
        self.setIconSize(QSize(_ICON_W, _ICON_H))
        self.setFixedHeight(26)
        # The glyph and meter alone are a valid control, so the chip never
        # forces the composer wider: the bar may squeeze it to icon width and
        # ``set_compact`` drops the word instead of letting it clip.
        self.setMinimumWidth(26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme = "Dark"
        self._levels = []
        self._value = ""
        self._label = ""
        self._compact = False
        self.set_levels([], "")

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_levels(self, levels, value: str) -> None:
        self._levels = [str(level) for level in (levels or [])]
        self._value = normalize(value, self._levels)
        # Zero levels means the endpoint takes no thinking field at all, so the
        # chip is not shown; one level is a fixed setting and stays visible but
        # inert, exactly like ZCode's non-interactive single-stop control.
        self.setVisible(bool(self._levels))
        self.setEnabled(len(self._levels) > 1)
        self._label = label_for(self._value) if self._levels else ""
        self._apply_label()
        if not self._levels:
            tooltip = "当前供应商未配置思考档位"
        elif len(self._levels) == 1:
            tooltip = "思考强度：{}（固定）".format(label_for(self._value))
        else:
            tooltip = "思考强度：{}\n点击调整档位".format(label_for(self._value))
        self.setToolTip(tooltip)
        self._sync_icon()

    def set_compact(self, compact: bool) -> None:
        """Drops the text label when the composer is too narrow for it.

        ZCode's toolbar does the same in its compact layout: the glyph and the
        meter already say which level is active, the word would just be cut.
        """
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setProperty("compact", compact)
        self.style().unpolish(self)
        self.style().polish(self)
        if compact:
            self.setFixedWidth(26)
        else:
            self.setMinimumWidth(26)
            self.setMaximumWidth(16777215)
        self._apply_label()

    def _apply_label(self) -> None:
        self.setText("" if self._compact else self._label)

    def levels(self):
        return list(self._levels)

    def value(self) -> str:
        return self._value

    def percent(self) -> int:
        filled, total = progress(self._value, self._levels)
        return int(round(filled * 100.0 / total)) if total else 0

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self._sync_icon()

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def _sync_icon(self) -> None:
        tokens = tokens_for(self._theme)
        canvas = QPixmap(_ICON_W * _SCALE, _ICON_H * _SCALE)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        glyph = qta.icon(
            "fa5s.brain", color=tokens["text_secondary"]
        ).pixmap(12 * _SCALE, 12 * _SCALE)
        painter.drawPixmap(0, _SCALE, glyph)

        left = 15 * _SCALE
        top = _SCALE
        width = 3 * _SCALE
        height = 12 * _SCALE
        radius = width / 2.0
        painter.setBrush(QColor(tokens["border_strong"]))
        painter.drawRoundedRect(left, top, width, height, radius, radius)

        percent = self.percent()
        if percent > 0:
            filled = max(width, int(round(height * percent / 100.0)))
            painter.setBrush(QColor(tokens["success"]))
            painter.drawRoundedRect(
                left, top + height - filled, width, filled, radius, radius
            )
        painter.end()
        canvas.setDevicePixelRatio(float(_SCALE))
        self.setIcon(canvas)


__all__ = ["ThoughtChip"]
