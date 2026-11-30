# -*- coding: utf-8 -*-
"""Hover action strip under a chat row: copy, edit and the message time.

Split out of ``ai_chat_message`` so both modules stay well under 300 lines.
ZCode reveals these actions on row hover and keeps them out of the layout until
then, which is why the strip reserves its own height instead of growing.
"""

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget
import qtawesome as qta

from ..theme import tokens_for


def format_message_time(created_at):
    """ZCode shows the row time only when the message carries a timestamp."""
    if not created_at:
        return ""
    from datetime import datetime

    try:
        return datetime.fromtimestamp(float(created_at)).strftime("%H:%M")
    except (TypeError, ValueError, OSError):
        return ""


class MessageActions(QWidget):
    """A reserved-height action strip revealed when the message row is hovered."""

    editRequested = Signal()

    def __init__(self, align_right=False, parent=None, editable=False):
        super(MessageActions, self).__init__(parent)
        self.setObjectName("chat_actions")
        self.setFixedHeight(22)
        self._theme = "Dark"
        self._copy_text = ""
        self._complete = False
        self._editable = bool(editable)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        if align_right:
            layout.addStretch(1)

        self.btn_copy = self._button("fa5s.copy", "复制", self._copy)
        layout.addWidget(self.btn_copy)

        self.btn_edit = None
        if self._editable:
            self.btn_edit = self._button("fa5s.pen", "编辑并重新发送", self.editRequested.emit)
            layout.addWidget(self.btn_edit)

        if not align_right:
            layout.addStretch(1)

        # ZCode closes the action strip with the row time in both directions.
        self.time_label = QLabel(self)
        self.time_label.setObjectName("chat_time")
        self.time_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        layout.addWidget(self.time_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.setInterval(1200)
        self._reset_timer.timeout.connect(self._reset_copy_icon)
        self.apply_theme(self._theme)

    def _button(self, icon_name, tooltip, slot):
        button = QToolButton(self)
        button.setObjectName("chat_action")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(22, 22)
        button.setIconSize(QSize(13, 13))
        button.setToolTip(tooltip)
        button.setProperty("icon_name", icon_name)
        button.clicked.connect(slot)
        button.hide()
        return button

    # ------------------------------------------------------------------
    def set_text(self, text):
        self._copy_text = text or ""

    def set_time(self, text):
        self.time_label.setText(text or "")
        self.time_label.setToolTip(text or "")

    def set_complete(self, complete):
        self._complete = bool(complete)
        if self._complete:
            self.setVisible(True)
        else:
            self.setVisible(False)
            self._hide_buttons()

    def reveal(self, visible):
        if not self._complete:
            return
        for button in self._buttons():
            button.setVisible(bool(visible))

    def _buttons(self):
        buttons = [self.btn_copy]
        if self.btn_edit is not None:
            buttons.append(self.btn_edit)
        return buttons

    def _hide_buttons(self):
        for button in self._buttons():
            button.hide()

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        for button in self._buttons():
            button.setIcon(
                qta.icon(
                    str(button.property("icon_name")),
                    color=tokens["text_muted"],
                )
            )
        self.time_label.setStyleSheet("color: %s;" % tokens["text_disabled"])

    def _copy(self):
        if not self._copy_text:
            return
        QGuiApplication.clipboard().setText(self._copy_text)
        self.btn_copy.setIcon(
            qta.icon("fa5s.check", color=tokens_for(self._theme)["success"])
        )
        self.btn_copy.setToolTip("已复制")
        self._reset_timer.start()

    def _reset_copy_icon(self):
        self.btn_copy.setIcon(
            qta.icon("fa5s.copy", color=tokens_for(self._theme)["text_muted"])
        )
        self.btn_copy.setToolTip("复制")
