# -*- coding: utf-8 -*-
"""Draft empty state for the AI column: greeting, hint and prompt chips."""

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import tokens_for

SUGGESTIONS = (
    "画一个 M8 法兰盘",
    "创建一个带圆角的盒子",
    "检查当前脚本并修复运行错误",
)


def _greeting_text():
    hour = datetime.now().hour
    if 5 <= hour < 9:
        return "早上好，接下来交给我"
    if 9 <= hour < 12:
        return "上午好，接下来交给我"
    if 12 <= hour < 14:
        return "中午好，接下来交给我"
    if 14 <= hour < 18:
        return "下午好，接下来交给我"
    if 18 <= hour < 23:
        return "晚上好，接下来交给我"
    return "夜深了，接下来交给我"


class ChatEmptyState(QWidget):
    """Greeting block shown before the first message of a conversation."""

    suggestionSelected = Signal(str)

    def __init__(self, parent=None):
        super(ChatEmptyState, self).__init__(parent)
        self.setObjectName("chat_empty")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._theme = "Dark"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 16, 4, 16)
        layout.setSpacing(8)
        layout.addStretch(1)

        self.icon_label = QLabel(self)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_label)

        self.greeting_label = QLabel(_greeting_text(), self)
        self.greeting_label.setObjectName("chat_greeting")
        self.greeting_label.setWordWrap(True)
        self.greeting_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.greeting_label)

        hint = QLabel("描述你要的零件，或从下面开始：", self)
        hint.setObjectName("chat_hint")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        layout.addSpacing(10)

        self.chips = []
        for text in SUGGESTIONS:
            chip = QPushButton(text, self)
            chip.setObjectName("prompt_chip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            chip.setFixedHeight(34)
            chip.clicked.connect(
                lambda _=False, value=text: self.suggestionSelected.emit(value)
            )
            layout.addWidget(chip)
            self.chips.append(chip)

        layout.addStretch(1)
        self.update_greeting()
        self.apply_theme(self._theme)

    def update_greeting(self):
        self.greeting_label.setText(_greeting_text())

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.icon_label.setPixmap(
            qta.icon("fa5s.cube", color=tokens["text_disabled"]).pixmap(44, 44)
        )
