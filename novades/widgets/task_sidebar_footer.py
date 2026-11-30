# -*- coding: utf-8 -*-
"""Sidebar footer: signed-in account on the left, settings on the right."""

FAKE_ACCOUNT_NAME = "林知远"
FAKE_ACCOUNT_EMAIL = "lin@novades.dev"

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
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
from .task_sidebar_items import ElidedLabel


class SidebarFooter(QWidget):
    """ZCode-style footer with a compact account chip and a gear action."""

    menuRequested = Signal()
    settingsRequested = Signal()

    def __init__(self, name, subtitle="", parent=None):
        super(SidebarFooter, self).__init__(parent)
        self.setObjectName("sidebar_footer")
        self.setFixedHeight(54)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 8)
        layout.setSpacing(4)

        self.profile_button = QPushButton(self)
        self.profile_button.setObjectName("sidebar_profile")
        self.profile_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.profile_button.setFixedHeight(38)
        profile_layout = QHBoxLayout(self.profile_button)
        profile_layout.setContentsMargins(4, 0, 6, 0)
        profile_layout.setSpacing(8)

        self.avatar = QLabel(self.profile_button)
        self.avatar.setObjectName("sidebar_avatar")
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setFixedSize(24, 24)
        self.avatar.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        profile_layout.addWidget(self.avatar)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(0)
        self.name_label = ElidedLabel(name, self.profile_button)
        self.name_label.setObjectName("sidebar_profile_name")
        self.name_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        text_layout.addWidget(self.name_label)
        self.sub_label = ElidedLabel(subtitle, self.profile_button)
        self.sub_label.setObjectName("sidebar_profile_sub")
        self.sub_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.sub_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        text_layout.addWidget(self.sub_label)
        profile_layout.addLayout(text_layout, stretch=1)

        self.profile_button.clicked.connect(self.menuRequested.emit)
        layout.addWidget(self.profile_button, stretch=1)

        self.settings_button = QToolButton(self)
        self.settings_button.setObjectName("sidebar_icon_button")
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setFixedSize(28, 28)
        self.settings_button.setToolTip("首选项设置")
        self.settings_button.clicked.connect(self.settingsRequested.emit)
        self.settings_button.setIconSize(QSize(16, 16))
        layout.addWidget(self.settings_button)

        self.apply_theme(current_tokens())

    def set_account(self, name, subtitle=""):
        """Shows the signed-in user; a fake account until login ships."""
        self.name_label.setText(name)
        self.sub_label.setText(subtitle)
        self.sub_label.setVisible(bool(subtitle))
        self.profile_button.setToolTip(
            "{}（{}）".format(name, subtitle) if subtitle else name
        )

    def set_workspace(self, name, subtitle=""):
        """Compatibility alias for older callers."""
        self.set_account(name, subtitle)

    def apply_theme(self, tokens):
        self.avatar.setPixmap(
            qta.icon(
                "fa5s.user-circle", color=tokens["text_secondary"]
            ).pixmap(15, 15)
        )
        self.settings_button.setIcon(
            qta.icon("fa5s.cog", color=tokens["text_secondary"])
        )
