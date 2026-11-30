# -*- coding: utf-8 -*-
"""Header bar for the AI assistant column (title, status, new-chat action)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
import qtawesome as qta

from ..theme import tokens_for


def build_header(panel):
    """Creates the header and exposes its widgets on ``panel``."""
    tokens = tokens_for("Dark")
    header_bar = QFrame(panel)
    header_bar.setObjectName("ai_panel_header")
    header_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    header_bar.setFixedHeight(44)

    layout = QHBoxLayout(header_bar)
    layout.setContentsMargins(10, 6, 8, 6)
    layout.setSpacing(8)

    panel.btn_collapse = QPushButton(header_bar)
    panel.btn_collapse.setObjectName("panel_toggle")
    panel.btn_collapse.setFixedSize(28, 28)
    panel.btn_collapse.setCursor(Qt.CursorShape.PointingHandCursor)
    panel.btn_collapse.setToolTip("收起 AI 助手列")
    panel.btn_collapse.clicked.connect(panel.toggle_collapse)
    layout.addWidget(panel.btn_collapse)

    panel.title_label = QLabel("AI 助手", header_bar)
    panel.title_label.setObjectName("panel_title")
    layout.addWidget(panel.title_label)
    layout.addStretch(1)

    panel.status_dot = QLabel(header_bar)
    panel.status_dot.setObjectName("ai_status_dot")
    panel.status_dot.setProperty("state", "ready")
    panel.status_dot.setFixedSize(6, 6)
    layout.addWidget(panel.status_dot)

    panel.status_text = QLabel("就绪", header_bar)
    panel.status_text.setObjectName("ai_status_text")
    layout.addWidget(panel.status_text)

    panel.btn_clear = QPushButton(header_bar)
    panel.btn_clear.setObjectName("icon_button")
    panel.btn_clear.setFixedSize(26, 26)
    panel.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
    panel.btn_clear.setToolTip("新对话（清空上下文）")
    panel.btn_clear.setIcon(qta.icon("fa5s.broom", color=tokens["text_muted"]))
    panel.btn_clear.clicked.connect(panel.clear_chat)
    layout.addWidget(panel.btn_clear)

    return header_bar
