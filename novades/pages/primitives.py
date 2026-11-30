# -*- coding: utf-8 -*-
"""Shared primitives for the full-page views (automations, plugin market).

The page language follows ZCode: a 44px breadcrumb header, a centred content
column with a large title, pill tabs, rounded cards and quiet hover states.
"""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import current_tokens


def icon(name, role="text_secondary"):
    return qta.icon(name, color=current_tokens()[role])


def label(text, object_name, parent=None):
    widget = QLabel(str(text), parent)
    widget.setObjectName(object_name)
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return widget


class PillButton(QPushButton):
    """Rounded, checkable filter chip (status filter / segment switch)."""

    def __init__(self, text, parent=None, small=False):
        super(PillButton, self).__init__(str(text), parent)
        self.setObjectName("page_pill")
        self.setProperty("small", bool(small))
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(24 if small else 28)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class PageButton(QPushButton):
    """Primary / secondary page action button with an optional icon."""

    def __init__(self, text, icon_name=None, primary=False, parent=None):
        super(PageButton, self).__init__(str(text), parent)
        self.setObjectName("page_primary_button" if primary else "page_button")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(30)
        self.setIconSize(QSize(14, 14))
        if icon_name:
            self.setIcon(icon(icon_name, "on_accent" if primary else "text_secondary"))
        self._primary = primary

    def set_icon_name(self, name):
        self.setIcon(icon(name, "on_accent" if self._primary else "text_secondary"))


class IconButton(QToolButton):
    """28px icon-only action (refresh, menu, more)."""

    def __init__(self, icon_name, tooltip="", parent=None):
        super(IconButton, self).__init__(parent)
        self.setObjectName("page_icon_button")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(28, 28)
        self.setIconSize(QSize(15, 15))
        self.setToolTip(tooltip)
        self._icon_name = icon_name
        self.refresh_icon()

    def refresh_icon(self):
        self.setIcon(icon(self._icon_name, "text_secondary"))


class Card(QFrame):
    """Rounded surface used for task cards, template cards and detail panels."""

    clicked = Signal()

    def __init__(self, parent=None, object_name="page_card", height=None):
        super(Card, self).__init__(parent)
        self.setObjectName(object_name)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # QSS :hover only fires for widgets that opt into hover events.
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if height is not None:
            self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super(Card, self).mousePressEvent(event)


class Avatar(QWidget):
    """40px rounded square with the item's initial, ZCode's store avatar."""

    def __init__(self, initial="?", size=40, parent=None):
        super(Avatar, self).__init__(parent)
        self._initial = str(initial or "?")[:1].upper()
        self._size = int(size)
        self.setFixedSize(self._size, self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_initial(self, text):
        self._initial = str(text or "?")[:1].upper()
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        tokens = current_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self._size - 1, self._size - 1)
        painter.setPen(QPen(QColor(tokens["border"]), 1))
        painter.setBrush(QColor(tokens["bg_card_alt"]))
        painter.drawRoundedRect(rect, 10, 10)
        font = painter.font()
        font.setPixelSize(max(11, self._size // 3))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(tokens["text_secondary"]))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._initial)


class ToggleSwitch(QAbstractButton):
    """Compact 34x20 switch used by the plugin rows."""

    def __init__(self, parent=None):
        super(ToggleSwitch, self).__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(34, 20)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        tokens = current_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        checked = self.isChecked()
        track = QColor(tokens["accent"] if checked else tokens["bg_input"])
        border = QColor(tokens["accent"] if checked else tokens["border_strong"])
        painter.setPen(QPen(border, 1))
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0.5, 1.5, 33, 17), 8.5, 8.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff") if checked else QColor(tokens["text_secondary"]))
        left = 16.5 if checked else 2.5
        painter.drawEllipse(QRectF(left, 3.5, 13, 13))


class EmptyState(QFrame):
    """ZCode's large dashed-free empty card with a message and actions."""

    def __init__(self, message, parent=None, height=226):
        super(EmptyState, self).__init__(parent)
        self.setObjectName("page_empty_state")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(height)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 8, 16, 16)
        outer.setSpacing(18)
        outer.addStretch(1)
        self.message = label(message, "page_empty_title", self)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        outer.addWidget(self.message)
        self.actions = QHBoxLayout()
        self.actions.setContentsMargins(0, 0, 0, 0)
        self.actions.setSpacing(10)
        self.actions.addStretch(1)
        outer.addLayout(self.actions)
        outer.addStretch(1)

    def add_action(self, widget):
        self.actions.addWidget(widget)
        self.actions.addStretch(1)
        return widget


class SectionHeader(QWidget):
    """Section title with an optional right-hand action."""

    def __init__(self, title, parent=None):
        super(SectionHeader, self).__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.title = label(title, "page_section_title", self)
        layout.addWidget(self.title)
        layout.addStretch(1)
        self._layout = layout

    def add_action(self, widget):
        self._layout.addWidget(widget)
        return widget

    def set_title(self, text):
        self.title.setText(str(text))
