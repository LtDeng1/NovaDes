# -*- coding: utf-8 -*-
"""Shared shell for the model settings page's small modal forms."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)
import qtawesome as qta

from ...theme import current_theme, tokens_for
from .controls import IntInput, SectionLabel


class _FormDialog(QDialog):
    """A title, labelled fields, and a cancel/confirm footer."""

    def __init__(self, parent, title, hint=""):
        super(_FormDialog, self).__init__(parent)
        self.setObjectName("model_form_dialog")
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)
        self._theme = current_theme()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 16)
        outer.setSpacing(12)

        self.title = SectionLabel(title, self)
        self.title.setObjectName("model_form_title")
        outer.addWidget(self.title)
        if hint:
            note = SectionLabel(hint, self)
            note.setObjectName("model_form_hint")
            note.setWordWrap(True)
            outer.addWidget(note)

        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        outer.addLayout(self.body)
        outer.addStretch(1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addStretch(1)
        self.btn_cancel = QPushButton("取消", self)
        self.btn_cancel.setObjectName("model_secondary_button")
        self.btn_cancel.setFixedHeight(28)
        self.btn_cancel.clicked.connect(self.reject)
        footer.addWidget(self.btn_cancel)
        self.btn_ok = QPushButton("确定", self)
        self.btn_ok.setObjectName("model_primary_button")
        self.btn_ok.setFixedHeight(28)
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._accept_if_valid)
        footer.addWidget(self.btn_ok)
        outer.addLayout(footer)

    def add_field(self, label, placeholder="", initial="", password=False):
        field = QLineEdit(self)
        field.setObjectName("model_form_input")
        field.setFixedHeight(32)
        field.setPlaceholderText(placeholder)
        field.setText(initial)
        if password:
            field.setEchoMode(QLineEdit.EchoMode.Password)
        self.body.addLayout(self._block(label, field))
        return field

    def add_int_field(
        self,
        label,
        minimum=0,
        maximum=1_000_000,
        suffix="tokens",
        initial=0,
    ):
        field = IntInput(minimum, maximum, suffix, self)
        field.set_value(initial)
        self.body.addLayout(self._block(label, field))
        return field

    def add_note(self, text):
        note = SectionLabel(text, self)
        note.setObjectName("model_form_hint")
        note.setWordWrap(True)
        self.body.addWidget(note)
        return note

    def _block(self, label, field):
        block = QVBoxLayout()
        block.setSpacing(4)
        block.addWidget(SectionLabel(label, self))
        block.addWidget(field)
        return block

    def _accept_if_valid(self) -> None:
        if self.is_valid():
            self.accept()

    def is_valid(self) -> bool:
        return True

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.btn_ok.setIcon(qta.icon("fa5s.check", color=tokens["on_accent"]))
        self.btn_cancel.setIcon(qta.icon("fa5s.times", color=tokens["text_secondary"]))


__all__ = ["_FormDialog"]