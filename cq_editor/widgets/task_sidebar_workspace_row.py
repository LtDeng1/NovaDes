# -*- coding: utf-8 -*-
"""Workspace group header row for the sidebar's grouped task list."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QWidget,
)
import qtawesome as qta

from ..projects import KIND_WORKSPACE
from ..theme import current_tokens
from .elided_label import ElidedLabel


def _transparent(widget):
    widget.setAttribute(Qt.WA_TransparentForMouseEvents, True)
    return widget


class WorkspaceRow(QWidget):
    """34px group header: chevron, folder icon, name, task count, menu."""

    menuRequested = Signal()
    toggleRequested = Signal()
    activateRequested = Signal()
    newTaskRequested = Signal()

    def __init__(self, name, count=0, kind=KIND_WORKSPACE, expanded=True,
                 parent=None):
        super().__init__(parent)
        self._kind = kind
        self._count = count
        self.setObjectName("workspace_row")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 4, 0)
        layout.setSpacing(4)

        self.chevron = QToolButton(self)
        self.chevron.setObjectName("workspace_chevron")
        self.chevron.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chevron.setFixedSize(18, 18)
        self.chevron.setIconSize(QSize(10, 10))
        self.chevron.setToolTip("展开/收起此工作区的任务")
        self.chevron.clicked.connect(self.toggleRequested.emit)
        layout.addWidget(self.chevron)

        self.icon_label = _transparent(QLabel(self))
        self.icon_label.setFixedWidth(16)
        layout.addWidget(self.icon_label)

        self.name_label = _transparent(ElidedLabel(name, self))
        self.name_label.setObjectName("sidebar_workspace_name")
        self.name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.name_label, stretch=1)

        self.meta_label = _transparent(QLabel(self))
        self.meta_label.setObjectName("sidebar_workspace_meta")
        layout.addWidget(self.meta_label)

        self.new_task_button = QToolButton(self)
        self.new_task_button.setObjectName("sidebar_row_action")
        self.new_task_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_task_button.setFixedSize(24, 24)
        self.new_task_button.setIconSize(QSize(12, 12))
        self.new_task_button.setToolTip("在此工作区新建任务")
        self.new_task_button.clicked.connect(self.newTaskRequested.emit)
        # A file row is a legacy entry, not a workspace to start a task in.
        self.new_task_button.setVisible(kind == KIND_WORKSPACE)
        layout.addWidget(self.new_task_button)

        self.action_button = QToolButton(self)
        self.action_button.setObjectName("sidebar_row_action")
        self.action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_button.setFixedSize(24, 24)
        self.action_button.setIconSize(QSize(14, 14))
        self.action_button.setToolTip("更多操作")
        self.action_button.hide()
        self.action_button.clicked.connect(self.menuRequested.emit)
        layout.addWidget(self.action_button)

        self.set_expanded(expanded)
        self.set_count(count)
        self.apply_theme(current_tokens())

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    def set_expanded(self, expanded):
        self._expanded = bool(expanded)
        name = "fa5s.chevron-down" if self._expanded else "fa5s.chevron-right"
        self.chevron.setIcon(
            qta.icon(name, color=current_tokens()["text_muted"])
        )

    def set_count(self, count):
        self._count = int(count)
        if self._kind == KIND_WORKSPACE:
            self.meta_label.setText("{} 个任务".format(self._count))
        else:
            self.meta_label.setText("文件")

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        # Clicking anywhere but the chevron/ellipsis activates the workspace.
        if event.button() == Qt.MouseButton.LeftButton:
            self.activateRequested.emit()
        super().mousePressEvent(event)

    def set_name(self, name):
        self.name_label.setText(name)

    # ------------------------------------------------------------------
    # Hover / theme
    # ------------------------------------------------------------------
    def enterEvent(self, event):  # noqa: N802 - Qt override
        self.meta_label.hide()
        self.action_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self.action_button.hide()
        self.meta_label.show()
        super().leaveEvent(event)

    def apply_theme(self, tokens):
        self.icon_label.setPixmap(
            qta.icon("fa5s.folder", color=tokens["text_secondary"]).pixmap(16, 16)
        )
        self.action_button.setIcon(
            qta.icon("fa5s.ellipsis-h", color=tokens["text_muted"])
        )
        self.new_task_button.setIcon(
            qta.icon("fa5s.plus", color=tokens["text_muted"])
        )
        self.set_expanded(self._expanded)
