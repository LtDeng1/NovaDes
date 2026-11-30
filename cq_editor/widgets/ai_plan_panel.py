# -*- coding: utf-8 -*-
"""Collapsible task-plan card above the composer.

Mirrors ZCode's ``TodoPanel``:

* nothing is shown until the model declares a plan, and the card disappears
  again once every step is done — a finished list would only suggest that work
  is still outstanding;
* collapsed it is one line: a spinner while the run is live, otherwise the
  list icon, the step in progress and a ``done/total`` counter;
* expanded it lists the unfinished steps only, so the card does not grow with
  every completed item.
"""

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import tokens_for
from .ai_plan_list import PlanStepList
from .elided_label import ElidedLabel


class PlanPanel(QFrame):
    """One-line summary that expands into the remaining plan steps."""

    def __init__(self, parent=None):
        super(PlanPanel, self).__init__(parent)
        self.setObjectName("chat_plan_panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._theme = "Dark"
        self._steps = []
        self._running = False
        self._expanded = False
        self._spin = 0
        self._timer = QTimer(self)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self._tick)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = QWidget(self)
        self.header.setObjectName("chat_plan_header")
        self.header.setFixedHeight(30)
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self.header)
        row.setContentsMargins(10, 0, 6, 0)
        row.setSpacing(8)

        self.icon_label = QLabel(self.header)
        self.icon_label.setFixedSize(14, 14)
        self.icon_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.title_label = ElidedLabel("", self.header)
        self.title_label.setObjectName("chat_plan_title")
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.title_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.title_label, stretch=1)

        self.count_label = QLabel(self.header)
        self.count_label.setObjectName("chat_plan_count")
        self.count_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_toggle = QToolButton(self.header)
        self.btn_toggle.setObjectName("chat_plan_toggle")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setFixedSize(20, 20)
        self.btn_toggle.setIconSize(QSize(12, 12))
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.setToolTip("展开任务计划")
        self.btn_toggle.toggled.connect(self._on_toggled)
        row.addWidget(self.btn_toggle, 0, Qt.AlignmentFlag.AlignVCenter)

        self.header.installEventFilter(self)
        outer.addWidget(self.header)

        self.body = QWidget(self)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(10, 0, 10, 8)
        body_layout.setSpacing(0)
        self.step_list = PlanStepList(self.body)
        body_layout.addWidget(self.step_list)
        self.body.hide()
        outer.addWidget(self.body)

        self.hide()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_plan(self, steps, running=False):
        """``steps`` are ``PlanStep`` objects from ``cq_editor.agent.plan``."""
        self._steps = list(steps or [])
        self._running = bool(running)
        self._sync()
        return self

    def set_running(self, running):
        self._running = bool(running)
        self._sync()

    def steps(self):
        return list(self._steps)

    @property
    def expanded(self):
        return self._expanded

    # ------------------------------------------------------------------
    def _sync(self):
        total = len(self._steps)
        done = sum(1 for step in self._steps if getattr(step, "done", False))
        all_done = bool(total) and done == total
        # A finished plan is hidden: leaving it up reads as pending work.
        if not total or all_done:
            self._timer.stop()
            self.hide()
            return
        self.show()
        self.count_label.setText("{}/{}".format(done, total))
        self.count_label.show()
        self.step_list.set_steps(
            [step for step in self._steps if not getattr(step, "done", False)]
        )
        self._sync_title()
        self._sync_icon()
        self._sync_chevron()
        if self._running and not self._expanded:
            self._timer.start()
        else:
            self._timer.stop()

    def _active_step(self):
        for status in ("in_progress", "pending"):
            for step in self._steps:
                if getattr(step, "status", "") == status:
                    return step
        return self._steps[-1] if self._steps else None

    def _sync_title(self):
        if self._expanded:
            # ZCode's expanded header names the list, not the active step;
            # otherwise the step would appear twice (header + first row).
            self.title_label.setText("任务计划")
            return
        step = self._active_step()
        title = getattr(step, "title", "") if step is not None else ""
        self.title_label.setText(title or "当前任务")

    def _sync_icon(self):
        tokens = tokens_for(self._theme)
        if self._running and not self._expanded:
            # ZCode spins a loader here; a rotated notch glyph reads the same
            # in Qt without an animated icon engine.
            pixmap = qta.icon(
                "fa5s.circle-notch", color=tokens["text"]
            ).pixmap(13, 13)
            transform = QTransform()
            transform.rotate((self._spin * 45) % 360)
            self.icon_label.setPixmap(
                pixmap.transformed(transform, Qt.TransformationMode.SmoothTransformation)
            )
        elif self._expanded:
            self.icon_label.setPixmap(
                qta.icon("fa5s.list", color=tokens["text"]).pixmap(13, 13)
            )
        else:
            self.icon_label.setPixmap(
                qta.icon("fa5s.list", color=tokens["text_secondary"]).pixmap(13, 13)
            )

    def _sync_chevron(self):
        name = "fa5s.chevron-down" if self._expanded else "fa5s.chevron-right"
        self.btn_toggle.setIcon(
            qta.icon(name, color=tokens_for(self._theme)["text_disabled"])
        )
        self.btn_toggle.setToolTip("收起任务计划" if self._expanded else "展开任务计划")

    def _tick(self):
        self._spin += 1
        self._sync_icon()

    # ------------------------------------------------------------------
    # Interaction / theme
    # ------------------------------------------------------------------
    def _on_toggled(self, checked):
        self._expanded = bool(checked)
        self.body.setVisible(self._expanded)
        self._sync_title()
        self._sync_icon()
        self._sync_chevron()
        if self._expanded:
            self._timer.stop()
        elif self._running:
            self._timer.start()

    def eventFilter(self, obj, event):
        if obj is self.header and event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self.btn_toggle.toggle()
                return True
        return super(PlanPanel, self).eventFilter(obj, event)

    def apply_theme(self, theme_name):
        self._theme = theme_name
        self.step_list.apply_theme(theme_name)
        self._sync_icon()
        self._sync_chevron()


__all__ = ["PlanPanel"]
