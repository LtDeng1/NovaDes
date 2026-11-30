# -*- coding: utf-8 -*-
"""Animated effects and paint helpers for the 思考强度 slider.

ZCode's highest stop is not a static gradient: soft bubbles drift up through
the bar and the surface catches a moving highlight.  This module owns those
moving parts, the thumb's breathing halo, the blue/gradient fill painter and
the small animator that glides between stops, so ``ThoughtSlider`` only has to
advance a clock and hand over its painter.  Nothing here owns an event loop;
the widget's timer drives ``advance`` and ``paint`` is called from the
slider's own ``paintEvent``.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath

_BUBBLE_COUNT = 9
_SWEEP_SECONDS = 2.4
_SWEEP_WIDTH = 64.0


class _Bubble:
    """One rising dot: position 0–1 over the fill, size, speed and wobble."""

    __slots__ = ("x", "y", "r", "speed", "phase", "wobble")

    def __init__(self, rng):
        self.x = rng.random()
        self.y = rng.random()
        self.r = rng.uniform(1.2, 2.8)
        self.speed = rng.uniform(0.10, 0.22)
        self.phase = rng.uniform(0.0, math.tau)
        self.wobble = rng.uniform(0.008, 0.020)


class FillAnimator(QObject):
    """Eases ``(fill ratio, thumb index)`` from the current state to a target."""

    def __init__(self, parent, on_frame):
        super(FillAnimator, self).__init__(parent)
        self._on_frame = on_frame
        self._from = (0.0, 0.0)
        self._to = (0.0, 0.0)
        self.value = (0.0, 0.0)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._frame)

    def snap(self, target) -> None:
        """Jumps to a state with no animation (first paint, or a drag)."""
        self._anim.stop()
        self.value = target
        self._on_frame(target)

    def run(self, target) -> None:
        """Glides to a state from wherever the previous frame stopped."""
        self._from = self.value
        self._to = target
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _frame(self, t) -> None:
        t = float(t)
        self.value = (
            self._from[0] + (self._to[0] - self._from[0]) * t,
            self._from[1] + (self._to[1] - self._from[1]) * t,
        )
        self._on_frame(self.value)


def paint_fill(painter: QPainter, rect: QRectF, radius: float, tokens,
               at_max: bool, enabled: bool, fx: "ThoughtEffects") -> None:
    """The filled track: theme blue below the top, gradient (and effects) at it."""
    if at_max:
        gradient = QLinearGradient(rect.topLeft(), rect.topRight())
        gradient.setColorAt(0.0, QColor(tokens["accent"]))
        gradient.setColorAt(1.0, QColor("#a855f7"))
        painter.setBrush(gradient)
    else:
        painter.setBrush(QColor(tokens["accent"]))
    painter.drawRoundedRect(rect, radius, radius)
    if at_max and enabled:
        fx.paint(painter, rect, radius)


def paint_glow(painter: QPainter, centre: QPointF, radius: float, tokens,
               alpha: int) -> None:
    """The thumb's breathing halo at the top level."""
    glow = QColor(tokens["accent"])
    glow.setAlpha(alpha)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(centre, radius, radius)


class ThoughtEffects:
    """Bubbles, the light sweep and the thumb glow, advanced by the caller."""

    def __init__(self):
        rng = random.Random(7)
        self._bubbles = [_Bubble(rng) for _ in range(_BUBBLE_COUNT)]
        self._phase = 0.0

    def advance(self, dt: float) -> None:
        self._phase += max(0.0, dt)
        for bubble in self._bubbles:
            bubble.y += bubble.speed * dt
            if bubble.y > 1.08:
                bubble.y = -0.08
                bubble.x = (bubble.x + 0.37) % 1.0

    def paint(self, painter: QPainter, rect: QRectF, radius: float) -> None:
        """Draws the bubbles and the highlight, clipped to the filled track."""
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        painter.setClipPath(clip)
        painter.setPen(Qt.PenStyle.NoPen)
        self._paint_bubbles(painter, rect)
        self._paint_sweep(painter, rect)
        painter.restore()

    def _paint_bubbles(self, painter: QPainter, rect: QRectF) -> None:
        height = max(1.0, rect.height())
        for bubble in self._bubbles:
            wobble = math.sin(self._phase * 1.7 + bubble.phase) * bubble.wobble
            x = rect.left() + (bubble.x + wobble) * rect.width()
            y = rect.bottom() - bubble.y * height
            fade = math.sin(math.pi * min(1.0, max(0.0, bubble.y)))
            painter.setBrush(QColor(255, 255, 255, int(70 * fade)))
            painter.drawEllipse(QPointF(x, y), bubble.r, bubble.r)

    def _paint_sweep(self, painter: QPainter, rect: QRectF) -> None:
        phase = (self._phase / _SWEEP_SECONDS) % 1.0
        x = rect.left() - _SWEEP_WIDTH + (
            rect.width() + _SWEEP_WIDTH * 2.0
        ) * phase
        sweep = QLinearGradient(x, 0.0, x + _SWEEP_WIDTH, 0.0)
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.5, QColor(255, 255, 255, 46))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(sweep)
        painter.drawRect(QRectF(x, rect.top(), _SWEEP_WIDTH, rect.height()))

    def glow_alpha(self) -> int:
        """The thumb halo's alpha: a slow breath between 40 and 96."""
        return int(68 + 28 * math.sin(self._phase * 3.2))


__all__ = ["FillAnimator", "ThoughtEffects", "paint_fill", "paint_glow"]