# -*- coding: utf-8 -*-
"""Model list for the provider detail pane.

ZCode's ``ProviderModelsSection`` is a bordered ``bg-input`` list of model rows
plus a 「+ 添加模型」 button above it, and a dashed empty state when the list is
empty.  Each row shows the model id in a mono face, a radio-like select action
and a delete button; the active model is the one the agent will call.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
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

from ...theme import tokens_for

ROW_HEIGHT = 32


class ModelRow(QFrame):
    """One model: radio dot, mono id, delete."""

    activateRequested = Signal(str)
    deleteRequested = Signal(str)
    editRequested = Signal(str)

    def __init__(self, model: str, active: bool, parent=None):
        super(ModelRow, self).__init__(parent)
        self.model = model
        self.setObjectName("model_row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(ROW_HEIGHT)
        self.setProperty("active", bool(active))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 0, 4, 0)
        row.setSpacing(8)

        self.radio = QLabel(self)
        self.radio.setFixedSize(14, 14)
        self.radio.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.radio, 0, Qt.AlignmentFlag.AlignVCenter)

        self.name = QLabel(model, self)
        self.name.setObjectName("model_row_name")
        self.name.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.name, 1)

        self.btn_edit = QToolButton(self)
        self.btn_edit.setObjectName("model_input_action")
        self.btn_edit.setFixedSize(22, 22)
        self.btn_edit.setIconSize(QSize(12, 12))
        self.btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_edit.setToolTip("模型参数：上下文窗口、输出上限、输入类型")
        self.btn_edit.clicked.connect(lambda: self.editRequested.emit(self.model))
        row.addWidget(self.btn_edit)

        self.btn_delete = QToolButton(self)
        self.btn_delete.setObjectName("model_row_delete")
        self.btn_delete.setFixedSize(22, 22)
        self.btn_delete.setIconSize(QSize(12, 12))
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.setToolTip("删除模型")
        self.btn_delete.clicked.connect(lambda: self.deleteRequested.emit(self.model))
        row.addWidget(self.btn_delete)

        self._theme = "Dark"
        self.apply_theme(self._theme)

    def set_active(self, active: bool) -> None:
        self.setProperty("active", bool(active))
        self.style().unpolish(self)
        self.style().polish(self)
        self._sync_radio()

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.btn_edit.setIcon(
            qta.icon("fa5s.sliders-h", color=tokens["text_muted"])
        )
        self.btn_delete.setIcon(qta.icon("fa5s.times", color=tokens["text_muted"]))
        self._sync_radio()

    def _sync_radio(self) -> None:
        tokens = tokens_for(self._theme)
        active = bool(self.property("active"))
        name = "fa5s.dot-circle" if active else "fa5s.circle"
        color = tokens["accent"] if active else tokens["text_disabled"]
        self.radio.setPixmap(qta.icon(name, color=color).pixmap(12, 12))

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.activateRequested.emit(self.model)
        super(ModelRow, self).mouseReleaseEvent(event)


class ModelList(QWidget):
    """Header row with the add button, then the bordered list."""

    activateRequested = Signal(str)
    deleteRequested = Signal(str)
    editRequested = Signal(str)
    addRequested = Signal()

    def __init__(self, parent=None):
        super(ModelList, self).__init__(parent)
        self.setObjectName("model_list_section")
        self._theme = "Dark"
        self._models = []
        self._active = ""
        self._rows = []

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        self.label = QLabel("模型", self)
        self.label.setObjectName("model_field_label")
        head.addWidget(self.label)
        head.addStretch(1)
        self.btn_add = QPushButton("添加模型", self)
        self.btn_add.setObjectName("model_add_button")
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add.setFixedHeight(28)
        self.btn_add.clicked.connect(self.addRequested.emit)
        head.addWidget(self.btn_add)
        column.addLayout(head)

        self.list_frame = QFrame(self)
        self.list_frame.setObjectName("model_list_frame")
        self.list_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.list_layout = QVBoxLayout(self.list_frame)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        column.addWidget(self.list_frame)

        self.empty = QFrame(self)
        self.empty.setObjectName("model_list_empty")
        self.empty.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.empty.setFixedHeight(48)
        empty_row = QHBoxLayout(self.empty)
        empty_row.setContentsMargins(14, 0, 14, 0)
        empty_row.setSpacing(8)
        self.empty_icon = QLabel(self.empty)
        self.empty_icon.setFixedSize(14, 14)
        empty_row.addWidget(self.empty_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.empty_label = QLabel("还没有模型，点击「添加模型」获取或填写模型。", self.empty)
        self.empty_label.setObjectName("model_empty_text")
        empty_row.addWidget(self.empty_label, 1)
        column.addWidget(self.empty)

        self.set_models([], "")
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    def set_models(self, models, active: str) -> None:
        self._models = [str(model) for model in (models or [])]
        self._active = active or (self._models[0] if self._models else "")
        self._rebuild()

    def models(self):
        return list(self._models)

    def active_model(self) -> str:
        return self._active

    def rows(self):
        return list(self._rows)

    def _rebuild(self) -> None:
        for row in self._rows:
            self.list_layout.removeWidget(row)
            # Reparent before deleting: ``deleteLater`` only runs on the next
            # event-loop turn, and a row left as a child would keep painting at
            # its old geometry, doubling the first model's text.
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        for model in self._models:
            row = ModelRow(model, model == self._active, self.list_frame)
            row.activateRequested.connect(self._on_activate)
            row.deleteRequested.connect(self.deleteRequested.emit)
            row.editRequested.connect(self.editRequested.emit)
            row.apply_theme(self._theme)
            self.list_layout.addWidget(row)
            self._rows.append(row)
        has_models = bool(self._models)
        self.list_frame.setVisible(has_models)
        self.empty.setVisible(not has_models)

    def _on_activate(self, model: str) -> None:
        self._active = model
        for row in self._rows:
            row.set_active(row.model == model)
        self.activateRequested.emit(model)

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.empty_icon.setPixmap(
            qta.icon("fa5s.info-circle", color=tokens["text_muted"]).pixmap(14, 14)
        )
        for row in self._rows:
            row.apply_theme(theme_name)


__all__ = ["ModelList", "ModelRow", "ROW_HEIGHT"]
