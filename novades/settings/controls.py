# -*- coding: utf-8 -*-
"""Editor controls for Parameter rows (switch, select, spin, colour)."""

from PySide6.QtCore import QObject, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from ..theme import current_tokens

VALUE_LABELS = {
    "Dark": "深色",
    "Light": "浅色",
    "Orthographic": "正交",
    "Perspective": "透视",
    "Stereo": "立体",
    "MonoLeftEye": "左眼单视",
    "MonoRightEye": "右眼单视",
    "QuadBuffer": "四缓冲",
    "Anaglyph": "红蓝立体",
    "RowInterlaced": "行交错",
    "ColumnInterlaced": "列交错",
    "ChessBoard": "棋盘交错",
    "SideBySide": "左右并排",
    "OverUnder": "上下并排",
    "Turntable": "转盘",
    "Trackball": "轨迹球",
}

_SUFFIXES = {
    "Autoreload delay": " 毫秒",
    "Maximum line length": " 列",
    "Font size": " px",
}


class _Binding(QObject):
    """Keeps one control in sync with its Parameter both ways."""

    def __init__(self, parameter, control, apply_value):
        super(_Binding, self).__init__(control)
        self._apply_value = apply_value
        parameter.sigValueChanged.connect(self._on_changed)

    def _on_changed(self, _parameter, value):
        try:
            self._apply_value(value)
        except RuntimeError:
            # The dialog may already be gone; Qt will drop the connection.
            pass


class ToggleSwitch(QAbstractButton):
    """A compact 38x22 switch matching ZCode's boolean settings."""

    def __init__(self, parent=None):
        super(ToggleSwitch, self).__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def sizeHint(self):  # noqa: N802 - Qt override
        return QSize(38, 22)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        tokens = current_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        checked = self.isChecked()

        track = QColor(tokens["accent"] if checked else tokens["bg_input"])
        border = QColor(tokens["accent"] if checked else tokens["border_strong"])
        painter.setPen(QPen(border, 1))
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0.5, 1.5, 37, 19), 9.5, 9.5)

        knob = QColor("#ffffff") if checked else QColor(tokens["text_secondary"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(knob)
        left = 19.5 if checked else 2.5
        painter.drawEllipse(QRectF(left, 3.5, 15, 15))
        painter.end()


def _swatch_icon(color):
    tokens = current_tokens()
    pixmap = QPixmap(36, 18)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor(tokens["border_strong"]), 1))
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(QRectF(0.5, 0.5, 35, 17), 4, 4)
    painter.end()
    return QIcon(pixmap)


class ColorButton(QPushButton):
    """Colour swatch + hex label that opens QColorDialog."""

    def __init__(self, parameter, parent=None):
        super(ColorButton, self).__init__(parent)
        self.setObjectName("settings_row_button")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(36, 18))
        self._parameter = parameter
        self._color = QColor(parameter.value())
        self._refresh()
        self.clicked.connect(self._choose)

        def apply(value):
            self._color = QColor(value)
            self._refresh()

        self._binding = _Binding(parameter, self, apply)

    def _refresh(self):
        self.setIcon(_swatch_icon(self._color))
        self.setText(self._color.name().upper())

    def _choose(self):
        chosen = QColorDialog.getColor(self._color, self, "选择颜色")
        if chosen.isValid():
            self._parameter.setValue((chosen.red(), chosen.green(), chosen.blue()))


def _bind_bool(parameter, control):
    def apply(value):
        blocked = control.blockSignals(True)
        control.setChecked(bool(value))
        control.blockSignals(blocked)

    control.setChecked(bool(parameter.value()))
    control.toggled.connect(lambda checked: parameter.setValue(bool(checked)))
    control._binding = _Binding(parameter, control, apply)


def _bind_list(parameter, control):
    def apply(value):
        index = control.findData(value)
        if index >= 0:
            blocked = control.blockSignals(True)
            control.setCurrentIndex(index)
            control.blockSignals(blocked)

    control.currentIndexChanged.connect(
        lambda _index: parameter.setValue(control.currentData())
    )
    control._binding = _Binding(parameter, control, apply)
    apply(parameter.value())


def _bind_int(parameter, control):
    def apply(value):
        blocked = control.blockSignals(True)
        control.setValue(int(value))
        control.blockSignals(blocked)

    control.valueChanged.connect(lambda value: parameter.setValue(int(value)))
    control._binding = _Binding(parameter, control, apply)
    apply(parameter.value())


def _bind_float(parameter, control):
    def apply(value):
        blocked = control.blockSignals(True)
        control.setValue(float(value))
        control.blockSignals(blocked)

    control.valueChanged.connect(lambda value: parameter.setValue(float(value)))
    control._binding = _Binding(parameter, control, apply)
    apply(parameter.value())


def _bind_text(parameter, control):
    def apply(value):
        if not control.hasFocus():
            blocked = control.blockSignals(True)
            control.setText(str(value or ""))
            control.blockSignals(blocked)

    control.editingFinished.connect(lambda: parameter.setValue(control.text()))
    control._binding = _Binding(parameter, control, apply)


def make_control(parameter, parent=None):
    """Builds the editor widget for one Parameter and binds it live."""
    kind = parameter.opts.get("type")
    if kind == "bool":
        control = ToggleSwitch(parent)
        _bind_bool(parameter, control)
        return control

    if kind == "list":
        control = QComboBox(parent)
        control.setObjectName("settings_control")
        values = list(parameter.opts.get("limits") or parameter.opts.get("values") or [])
        for value in values:
            control.addItem(VALUE_LABELS.get(str(value), str(value)), value)
        _bind_list(parameter, control)
        return control

    if kind == "int":
        control = QSpinBox(parent)
        control.setObjectName("settings_control")
        limits = parameter.opts.get("limits")
        control.setRange(*(limits if limits else (-1_000_000, 1_000_000)))
        control.setSingleStep(int(parameter.opts.get("step", 1) or 1))
        control.setSuffix(_SUFFIXES.get(parameter.name(), ""))
        _bind_int(parameter, control)
        return control

    if kind == "float":
        control = QDoubleSpinBox(parent)
        control.setObjectName("settings_control")
        limits = parameter.opts.get("limits")
        control.setRange(*(limits if limits else (-1e9, 1e9)))
        step = float(parameter.opts.get("step", 0.01) or 0.01)
        control.setSingleStep(abs(step))
        control.setDecimals(_decimals(parameter.value(), limits))
        control.setKeyboardTracking(False)
        _bind_float(parameter, control)
        return control

    if kind == "color":
        return ColorButton(parameter, parent)

    control = QLineEdit(parent)
    control.setObjectName("settings_control")
    control.setText(str(parameter.value() or ""))
    _bind_text(parameter, control)
    return control


def _decimals(value, limits):
    if limits and (float(limits[1]) - float(limits[0])) <= 2:
        return 2
    magnitude = abs(float(value or 0))
    if 0 < magnitude < 0.001:
        return 6
    if magnitude < 1:
        return 3
    return 2
