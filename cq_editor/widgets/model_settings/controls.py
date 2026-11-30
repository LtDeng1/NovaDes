# -*- coding: utf-8 -*-
"""Small controls shared by the model settings page.

The page follows ZCode's provider detail: a label above each field, a bordered
input group that can host a trailing icon button, and a 20px provider logo.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIntValidator, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ...theme import tokens_for
from ..elided_label import ElidedLabel


class SectionLabel(QLabel):
    """ZCode's ``text-ui-base text-foreground-subtle`` field label."""

    def __init__(self, text="", parent=None):
        super(SectionLabel, self).__init__(text, parent)
        self.setObjectName("model_field_label")


class ProfileLogo(QLabel):
    """20px provider mark; a qtawesome glyph in the preset's brand colour."""

    def __init__(self, size=20, parent=None):
        super(ProfileLogo, self).__init__(parent)
        self._size = int(size)
        self._theme = "Dark"
        self._icon = "fa5s.plug"
        self._color = ""
        self.setFixedSize(self._size, self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._sync()

    def set_profile(self, profile) -> None:
        from ...agent.profiles import preset_color, preset_icon

        self._icon = preset_icon(profile) if profile is not None else "fa5s.plug"
        self._color = preset_color(profile) if profile is not None else ""
        self._sync()

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self._sync()

    def _sync(self) -> None:
        tokens = tokens_for(self._theme)
        color = self._color or tokens["text_secondary"]
        self.setPixmap(qta.icon(self._icon, color=color).pixmap(self._size, self._size))


class StatusDot(QWidget):
    """2px-radius status dot: disabled / unavailable / ready."""

    _COLOURS = {
        "disabled": "text_disabled",
        "unavailable": "warning",
        "ready": "success",
    }

    def __init__(self, parent=None):
        super(StatusDot, self).__init__(parent)
        self._theme = "Dark"
        self._status = "unavailable"
        self.setFixedSize(8, 8)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_status(self, status: str) -> None:
        self._status = status if status in self._COLOURS else "unavailable"
        self.update()

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        tokens = tokens_for(self._theme)
        colour = QColor(tokens[self._COLOURS[self._status]])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(Qt.PenStyle.NoPen))
        painter.setBrush(colour)
        painter.drawEllipse(1, 1, 6, 6)
        painter.end()


class InputGroup(QFrame):
    """Bordered input shell that can hold a trailing icon button."""

    def __init__(self, parent=None):
        super(InputGroup, self).__init__(parent)
        self.setObjectName("model_input_group")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(32)
        row = QHBoxLayout(self)
        row.setContentsMargins(9, 0, 3, 0)
        row.setSpacing(2)
        self.field = QLineEdit(self)
        self.field.setObjectName("model_input")
        self.field.setFrame(False)
        self.field.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        row.addWidget(self.field, 1)
        self._row = row

    def add_trailing(self, button) -> None:
        self._row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)


class ApiKeyInput(InputGroup):
    """Password field with ZCode's eye toggle inside the border."""

    def __init__(self, parent=None):
        super(ApiKeyInput, self).__init__(parent)
        self._theme = "Dark"
        self.field.setEchoMode(QLineEdit.EchoMode.Password)
        self.field.setPlaceholderText("sk-...（本地模型可留空）")
        self.btn_eye = QToolButton(self)
        self.btn_eye.setObjectName("model_input_action")
        self.btn_eye.setFixedSize(24, 24)
        self.btn_eye.setIconSize(QSize(13, 13))
        self.btn_eye.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_eye.setCheckable(True)
        self.btn_eye.setToolTip("显示 API Key")
        self.btn_eye.toggled.connect(self._toggle)
        self.add_trailing(self.btn_eye)
        self._sync_eye()

    def _toggle(self, visible: bool) -> None:
        self.field.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.btn_eye.setToolTip("隐藏 API Key" if visible else "显示 API Key")
        self._sync_eye()

    def _sync_eye(self) -> None:
        tokens = tokens_for(self._theme)
        name = "fa5s.eye-slash" if self.btn_eye.isChecked() else "fa5s.eye"
        self.btn_eye.setIcon(qta.icon(name, color=tokens["text_muted"]))

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self._sync_eye()


class IntInput(InputGroup):
    """Integer field with a unit suffix, using the same bordered shell."""

    def __init__(
        self, minimum=1, maximum=1_000_000, suffix="", parent=None
    ):
        super(IntInput, self).__init__(parent)
        self._minimum = int(minimum)
        self._maximum = int(maximum)
        self.suffix = QLabel(suffix, self)
        self.suffix.setObjectName("model_input_suffix")
        self.suffix.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.field.setValidator(
            QIntValidator(self._minimum, self._maximum, self)
        )
        self.field.setPlaceholderText(str(self._minimum))
        self.add_trailing(self.suffix)

    def value(self):
        text = self.field.text().strip()
        if not text:
            return None
        try:
            number = int(text)
        except ValueError:
            return None
        return max(self._minimum, min(self._maximum, number))

    def set_value(self, value) -> None:
        try:
            number = int(value)
        except (TypeError, ValueError):
            number = self._minimum
        number = max(self._minimum, min(self._maximum, number))
        blocked = self.field.blockSignals(True)
        self.field.setText(str(number))
        self.field.blockSignals(blocked)

    def apply_theme(self, theme_name: str) -> None:
        self.suffix.setStyleSheet(
            "color: {}; background: transparent;".format(
                tokens_for(theme_name)["text_muted"]
            )
        )


class FieldBlock(QWidget):
    """Label + control stacked, with an optional right-aligned action."""

    def __init__(self, label, control, action=None, parent=None):
        super(FieldBlock, self).__init__(parent)
        self.setObjectName("model_field_block")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(6)
        self.label = SectionLabel(label, self)
        head.addWidget(self.label)
        head.addStretch(1)
        self.action = action
        if action is not None:
            head.addWidget(action)
        column.addLayout(head)
        self.control = control
        column.addWidget(control)


class ProviderHeaderName(ElidedLabel):
    """The provider title; elides rather than forcing the pane wider."""

    def __init__(self, text="", parent=None):
        super(ProviderHeaderName, self).__init__(text, parent)
        self.setObjectName("model_detail_name")


class SwitchToggle(QToolButton):
    """ZCode's enable switch in the provider header: a 36x20 pill with a knob."""

    def __init__(self, parent=None):
        super(SwitchToggle, self).__init__(parent)
        self.setObjectName("model_switch")
        self.setCheckable(True)
        self.setFixedSize(36, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("启用或停用该供应商")
        self._theme = "Dark"
        self.toggled.connect(lambda _checked: self.update())

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        tokens = tokens_for(self._theme)
        checked = self.isChecked()
        track = QColor(tokens["accent"] if checked else tokens["bg_input"])
        border = QColor(tokens["accent"] if checked else tokens["border_strong"])
        knob = QColor(tokens["on_accent"] if checked else tokens["text_muted"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(border, 1))
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0.5, 0.5, 35, 19), 9.5, 9.5)
        painter.setPen(QPen(Qt.PenStyle.NoPen))
        painter.setBrush(knob)
        x = 19.0 if checked else 3.0
        painter.drawEllipse(QRectF(x, 3.0, 14.0, 14.0))
        painter.end()
