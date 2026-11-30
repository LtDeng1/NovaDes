# -*- coding: utf-8 -*-
"""ZCode-style row widgets for the left sidebar.

The visual language follows ZCode's workspace sidebar: compact 32px rows,
a 16px leading status slot, rounded hover/selected surfaces, and an ellipsis
action that replaces the row metadata on hover.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QWidget,
)
import qtawesome as qta

from ..theme import current_tokens
from .elided_label import ElidedLabel

_STATUS_KEYS = {
    "已完成": "done",
    "完成": "done",
    "未完成": "warning",
    "进行中": "active",
    "运行中": "active",
    "草稿": "draft",
    "新建": "unread",
    "失败": "error",
    "出错": "error",
}


def _status_key(status):
    return _STATUS_KEYS.get(status, "draft")


def _transparent(widget):
    widget.setAttribute(Qt.WA_TransparentForMouseEvents, True)
    return widget


def row_item(height=34):
    """Blank list item sized for an embedded row widget."""
    item = QListWidgetItem()
    item.setSizeHint(QSize(200, height))
    return item


class StatusIndicator(QWidget):
    """ZCode's 16px leading slot: spinner, error dot or unread dot."""

    def __init__(self, status="草稿", parent=None):
        super().__init__(parent)
        self._status = _status_key(status)
        self._angle = 0
        self.setFixedSize(16, 16)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._timer = QTimer(self)
        self._timer.setInterval(90)
        self._timer.timeout.connect(self._tick)
        self.set_state(status)

    def set_state(self, status):
        self._status = _status_key(status)
        if self._status == "active":
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self):
        self._angle = (self._angle + 30) % 360
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        tokens = current_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._status == "active":
            pen = QPen(QColor(tokens["text_muted"]), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(
                QRectF(3, 3, 10, 10), -self._angle * 16, -270 * 16
            )
        elif self._status == "error":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["danger"]))
            painter.drawEllipse(QPointF(8, 8), 3, 3)
        elif self._status == "unread":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["info"]))
            painter.drawEllipse(QPointF(8, 8), 3.5, 3.5)
        elif self._status == "warning":
            # Unverified / not-complete is its own state, not a green check
            # and not a hard error.
            painter.setPen(QPen(QColor(tokens["warning"]), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(8, 8), 3.5, 3.5)


class SidebarNavRow(QPushButton):
    """32px navigation row: icon, label, optional shortcut hint."""

    def __init__(self, icon_name, text, shortcut_text=None, parent=None):
        super().__init__(parent)
        self._icon_name = icon_name
        self.setObjectName("sidebar_nav_row")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(8)

        self.icon_label = _transparent(QLabel(self))
        layout.addWidget(self.icon_label)

        self.title_label = _transparent(ElidedLabel(text, self))
        self.title_label.setObjectName("sidebar_nav_text")
        self.title_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.title_label, stretch=1)

        self.sc_label = None
        if shortcut_text:
            self.sc_label = _transparent(QLabel(shortcut_text, self))
            self.sc_label.setObjectName("sidebar_nav_shortcut")
            layout.addWidget(self.sc_label)

        self.apply_theme(current_tokens())

    def set_active(self, active):
        """Marks the row as the page currently open in the workspace."""
        blocked = self.blockSignals(True)
        self.setChecked(bool(active))
        self.blockSignals(blocked)
        self.setProperty("active", bool(active))
        self.style().unpolish(self)
        self.style().polish(self)

    def apply_theme(self, tokens):
        color = tokens["text"] if self.isChecked() else tokens["text_secondary"]
        self.icon_label.setPixmap(
            qta.icon(self._icon_name, color=color).pixmap(16, 16)
        )


class TaskRow(QWidget):
    """32px task row with status slot, title, metadata and hover action."""

    menuRequested = Signal()

    def __init__(self, task_name, status="草稿", parent=None):
        super(TaskRow, self).__init__(parent)
        self.setObjectName("task_row")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._status = status
        self._indent = 0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 4, 0)
        layout.setSpacing(8)
        self._layout = layout

        self.indicator = StatusIndicator(status, self)
        layout.addWidget(self.indicator)

        self.name_label = _transparent(ElidedLabel(task_name, self))
        self.name_label.setObjectName("sidebar_task_title")
        self.name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.name_label, stretch=1)

        self.meta_label = _transparent(QLabel(status, self))
        self.meta_label.setObjectName("sidebar_task_meta")
        layout.addWidget(self.meta_label)

        self.action_button = QToolButton(self)
        self.action_button.setObjectName("sidebar_row_action")
        self.action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_button.setFixedSize(24, 24)
        self.action_button.setIconSize(QSize(14, 14))
        self.action_button.setToolTip("更多操作")
        self.action_button.hide()
        self.action_button.clicked.connect(self.menuRequested.emit)
        layout.addWidget(self.action_button)

        self.apply_theme(current_tokens())

    def set_active(self, active):
        self.setProperty("active", bool(active))
        self.style().unpolish(self)
        self.style().polish(self)

    def set_status(self, status):
        self._status = status
        self.indicator.set_state(status)
        self.meta_label.setText(status)

    def set_name(self, name):
        self.name_label.setText(name)

    def set_indent(self, pixels):
        """Indents the row under its workspace header (ZCode's tree look)."""
        self._indent = int(pixels)
        self._layout.setContentsMargins(10 + self._indent, 0, 4, 0)

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self.meta_label.hide()
        self.action_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self.action_button.hide()
        self.meta_label.show()
        super().leaveEvent(event)

    def apply_theme(self, tokens):
        self.action_button.setIcon(
            qta.icon("fa5s.ellipsis-h", color=tokens["text_muted"])
        )
        self.indicator.update()


class ProjectRow(QWidget):
    """32px project/file row with folder icon and hover action."""

    menuRequested = Signal()

    def __init__(self, name, icon_name="fa5s.folder", suffix="", parent=None):
        super(ProjectRow, self).__init__(parent)
        self._icon_name = icon_name
        self.setObjectName("project_row")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 4, 0)
        layout.setSpacing(8)

        self.icon_label = _transparent(QLabel(self))
        self.icon_label.setFixedWidth(16)
        layout.addWidget(self.icon_label)

        self.name_label = _transparent(ElidedLabel(name, self))
        self.name_label.setObjectName("sidebar_project_name")
        self.name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.name_label, stretch=1)

        self.meta_label = _transparent(QLabel(suffix, self))
        self.meta_label.setObjectName("sidebar_project_meta")
        layout.addWidget(self.meta_label)

        self.action_button = QToolButton(self)
        self.action_button.setObjectName("sidebar_row_action")
        self.action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_button.setFixedSize(24, 24)
        self.action_button.setIconSize(QSize(14, 14))
        self.action_button.setToolTip("更多操作")
        self.action_button.hide()
        self.action_button.clicked.connect(self.menuRequested.emit)
        layout.addWidget(self.action_button)

        self.apply_theme(current_tokens())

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
            qta.icon(self._icon_name, color=tokens["text_secondary"]).pixmap(16, 16)
        )
        self.action_button.setIcon(
            qta.icon("fa5s.ellipsis-h", color=tokens["text_muted"])
        )
