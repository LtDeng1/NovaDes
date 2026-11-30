# -*- coding: utf-8 -*-
"""The composer's 思考强度 slider.

ZCode puts a discrete slider under the model list in the model menu: a track
whose left part fills as the level rises, one stop per level, a white thumb,
and — at the highest level — drifting bubbles over a blue-purple gradient.
Picking a stop selects that level; the keyboard can move it too.

NovaDes draws the same control with ``QPainter`` and keeps the level list as
data (see ``agent/reasoning.py``), so the widget never decides what a level
means.  The fill is theme blue up to 「高」 and keeps the blue→purple gradient
at 「最高」; a short animation carries the fill and thumb between stops, and the
top stop adds rising bubbles, a light sweep and a breathing thumb halo
(``ai_thought_fx``).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..theme import tokens_for
from .ai_thought_fx import FillAnimator, ThoughtEffects, paint_fill, paint_glow

_HEIGHT = 32
_THUMB = 22
_TRACK_H = 22
_STOP = 4


class ThoughtSlider(QWidget):
    """Discrete level slider: track, filled part, stops and thumb."""

    levelChanged = Signal(str)

    def __init__(self, parent=None):
        super(ThoughtSlider, self).__init__(parent)
        self.setObjectName("chat_thought_slider")
        self.setFixedHeight(_HEIGHT)
        self.setMinimumWidth(160)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme = "Dark"
        self._levels = []
        self._value = ""
        self._enabled = True
        self._hover_stop = -1
        self._dragging = False

        # Animated fill/thumb state, eased between stops by ``FillAnimator``.
        self._fill_ratio = 0.0
        self._thumb_t = 0.0
        self._animator = FillAnimator(self, self._on_frame)

        self._fx = ThoughtEffects()
        self._fx_timer = QTimer(self)
        self._fx_timer.setInterval(33)
        self._fx_timer.timeout.connect(self._tick_fx)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_levels(self, levels, value: str) -> None:
        from ..agent.reasoning import normalize

        self._levels = [str(level) for level in (levels or [])]
        self._value = normalize(value, self._levels)
        self.setEnabled(bool(self._levels))
        self._sync_state(animate=False)

    def levels(self):
        return list(self._levels)

    def value(self) -> str:
        return self._value

    def set_value(self, value: str, emit: bool = False) -> None:
        if value not in self._levels or value == self._value:
            return
        self._value = value
        self._sync_state(animate=not self._dragging)
        if emit:
            self.levelChanged.emit(value)

    def fill_ratio(self) -> float:
        """The fill drawn right now, 0–1 (it lags the target while animating)."""
        return self._fill_ratio

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self.update()

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------
    def _index(self) -> int:
        try:
            return self._levels.index(self._value)
        except ValueError:
            return -1

    def _track(self) -> QRectF:
        return QRectF(_THUMB / 2.0, (_HEIGHT - _TRACK_H) / 2.0,
                      max(1.0, self.width() - _THUMB), _TRACK_H)

    def _stop_x(self, index) -> float:
        track = self._track()
        if len(self._levels) <= 1:
            return track.center().x()
        span = track.width()
        return track.left() + span * float(index) / (len(self._levels) - 1)

    def _target_state(self) -> tuple[float, float]:
        """``(fill ratio, thumb stop index)`` for the selected level."""
        from ..agent.reasoning import progress

        filled, total = progress(self._value, self._levels)
        index = self._index()
        return (filled / total if total else 0.0, float(max(0, index)))

    def _at_max(self) -> bool:
        return bool(self._levels) and self._index() == len(self._levels) - 1

    # ------------------------------------------------------------------
    # Animation
    # ------------------------------------------------------------------
    def _sync_state(self, animate: bool) -> None:
        target = self._target_state()
        if animate and self.isVisible():
            self._animator.run(target)
        else:
            self._animator.snap(target)
        self._update_effects()
        self.update()

    def _on_frame(self, value) -> None:
        self._fill_ratio, self._thumb_t = value
        self.update()

    def _update_effects(self) -> None:
        run = self.isVisible() and self._enabled and self._at_max()
        if run and not self._fx_timer.isActive():
            self._fx_timer.start()
        elif not run and self._fx_timer.isActive():
            self._fx_timer.stop()

    def _tick_fx(self) -> None:
        self._fx.advance(0.033)
        self.update()

    def _index_at(self, x: float) -> int:
        if not self._levels:
            return -1
        if len(self._levels) == 1:
            return 0
        track = self._track()
        ratio = (x - track.left()) / max(1.0, track.width())
        index = int(round(ratio * (len(self._levels) - 1)))
        return max(0, min(len(self._levels) - 1, index))

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - Qt override
        if not self._levels:
            return
        tokens = tokens_for(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        track = self._track()
        radius = track.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens["bg_input"]))
        painter.drawRoundedRect(track, radius, radius)

        at_max = self._at_max()
        if self._fill_ratio > 0.001:
            width = _THUMB / 2.0 + track.width() * self._fill_ratio
            fill = QRectF(track.left(), track.top(), width, track.height())
            # Blue below the top stop; the top keeps its blue→purple gradient
            # and adds the moving effects.
            paint_fill(painter, fill, radius, tokens, at_max, self._enabled, self._fx)

        # Stops sit on top of the fill; filled ones turn white like ZCode's.
        for index in range(len(self._levels)):
            centre = self._stop_x(index)
            filled = index <= self._thumb_t + 0.001 and self._fill_ratio > 0.001
            painter.setBrush(
                QColor("#ffffff") if filled else QColor(tokens["text_disabled"])
            )
            size = _STOP * 1.75 if index == self._hover_stop else _STOP
            painter.drawEllipse(
                QPointF(centre, track.center().y()), size / 2.0, size / 2.0
            )

        # Thumb: white in both themes, matching ZCode's fixed slider thumb.
        thumb_x = self._stop_x(self._thumb_t) if self._levels else track.left()
        thumb_y = self.height() / 2.0
        if at_max and self._enabled:
            paint_glow(
                painter,
                QPointF(thumb_x, thumb_y),
                _THUMB / 2.0 + 5.0,
                tokens,
                self._fx.glow_alpha(),
            )
        painter.setBrush(QColor("#ffffff" if self._enabled else tokens["border_strong"]))
        painter.setPen(QPen(QColor(0, 0, 0, 40), 1))
        painter.drawEllipse(QPointF(thumb_x, thumb_y), _THUMB / 2.0, _THUMB / 2.0)
        painter.end()

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _commit(self, index: int) -> None:
        if index < 0 or index >= len(self._levels):
            return
        level = self._levels[index]
        if level != self._value:
            self._value = level
            # A drag snaps to the cursor; clicks and key presses glide.
            self._sync_state(animate=not self._dragging)
            self.levelChanged.emit(level)

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if not self.isEnabled():
            return
        self._commit(self._index_at(event.position().x()))

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        if not self.isEnabled():
            return
        index = self._index_at(event.position().x())
        if index != self._hover_stop:
            self._hover_stop = index
            self.update()
        self._dragging = bool(event.buttons() & Qt.MouseButton.LeftButton)
        if self._dragging:
            self._commit(index)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt override
        self._dragging = False
        super(ThoughtSlider, self).mouseReleaseEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._dragging = False
        if self._hover_stop != -1:
            self._hover_stop = -1
            self.update()
        super(ThoughtSlider, self).leaveEvent(event)

    def keyPressEvent(self, event):  # noqa: N802 - Qt override
        index = self._index()
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Down):
            self._commit(max(0, index - 1))
            return
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Up):
            self._commit(min(len(self._levels) - 1, index + 1))
            return
        if key == Qt.Key.Key_Home:
            self._commit(0)
            return
        if key == Qt.Key.Key_End:
            self._commit(len(self._levels) - 1)
            return
        super(ThoughtSlider, self).keyPressEvent(event)

    def setEnabled(self, enabled):  # noqa: N802 - Qt override
        self._enabled = bool(enabled)
        super(ThoughtSlider, self).setEnabled(self._enabled)
        self._update_effects()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super(ThoughtSlider, self).showEvent(event)
        self._sync_state(animate=False)
        self._update_effects()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._fx_timer.stop()
        super(ThoughtSlider, self).hideEvent(event)


__all__ = ["ThoughtSlider"]
