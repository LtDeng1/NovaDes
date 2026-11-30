"""Native controls for URDF joint values."""

from functools import partial
from math import pi

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QSlider, QWidget,
)


class JointControls(QWidget):
    valueChanged = Signal(str, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.form = QFormLayout(self)
        self.rows = {}

    def reset(self, robot):
        self.rows.clear()
        while self.form.rowCount():
            self.form.removeRow(0)
        for joint in (robot.ordered if robot is not None else ()):
            if joint.kind != "fixed":
                self._add(joint)
        if not self.rows:
            self.form.addRow(QLabel("当前模型没有可动关节。"))

    def _add(self, joint):
        unit = "m" if joint.kind == "prismatic" else "rad"
        low, high = joint.limits or (-pi, pi)
        if joint.mimic:
            readout = QLabel()
            self.rows[joint.name] = (readout, None, low, high)
            self.form.addRow(f"{joint.name} · {unit}（跟随 {joint.mimic[0]}）", readout)
            return
        row = QWidget(self)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        slider = QSlider(Qt.Orientation.Horizontal, row)
        slider.setRange(0, 1000)
        slider.setEnabled(low < high)
        slider.setAccessibleName(joint.name)
        spin = QDoubleSpinBox(row)
        spin.setDecimals(9)
        spin.setRange(*(joint.limits or (-1e12, 1e12)))
        spin.setSingleStep(0.001 if joint.kind == "prismatic" else 0.05)
        spin.setSuffix(f" {unit}")
        spin.setKeyboardTracking(False)
        spin.setAccessibleName(joint.name)
        line.addWidget(slider, 1)
        line.addWidget(spin)
        self.rows[joint.name] = (spin, slider, low, high)
        slider.valueChanged.connect(partial(self._from_slider, joint.name))
        spin.valueChanged.connect(partial(self.valueChanged.emit, joint.name))
        self.form.addRow(joint.name, row)

    def _from_slider(self, name, step):
        _, _, low, high = self.rows[name]
        self.valueChanged.emit(name, low + (high - low) * step / 1000)

    def update_values(self, values):
        for name, (widget, slider, low, high) in self.rows.items():
            value = values[name]
            if slider is None:
                widget.setText(f"{value:.9g}")
                continue
            with QSignalBlocker(widget), QSignalBlocker(slider):
                widget.setValue(value)
                ratio = 0 if low == high else min(1, max(0, (value - low) / (high - low)))
                slider.setValue(round(1000 * ratio))
