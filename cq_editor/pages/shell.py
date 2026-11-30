# -*- coding: utf-8 -*-
"""Full-page shell: breadcrumb header + scrollable centred content column.

The shell mirrors ZCode's workspace pages: a 44px header with a back button and
a breadcrumb, then a max-width content column the page itself fills.
"""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import current_tokens


class PageShell(QWidget):
    """A page that replaces the workspace area while it is open."""

    backRequested = Signal()

    def __init__(self, section_title, parent=None):
        super(PageShell, self).__init__(parent)
        self.setObjectName("page_shell")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._section_title = section_title

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = QFrame(self)
        self.header.setObjectName("page_header")
        self.header.setFixedHeight(44)
        header = QHBoxLayout(self.header)
        header.setContentsMargins(12, 0, 12, 0)
        header.setSpacing(6)

        self.btn_back = QToolButton(self.header)
        self.btn_back.setObjectName("page_back")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setFixedSize(26, 26)
        self.btn_back.setIconSize(QSize(15, 15))
        self.btn_back.setToolTip("返回工作区")
        self.btn_back.clicked.connect(self.backRequested.emit)
        header.addWidget(self.btn_back)

        self.crumb_section = QLabel(section_title, self.header)
        self.crumb_section.setObjectName("page_crumb")
        header.addWidget(self.crumb_section)

        self.crumb_sep = QLabel(self.header)
        self.crumb_sep.setObjectName("page_crumb_sep")
        self.crumb_sep.hide()
        header.addWidget(self.crumb_sep)

        self.crumb_current = QLabel("", self.header)
        self.crumb_current.setObjectName("page_crumb_current")
        self.crumb_current.hide()
        header.addWidget(self.crumb_current)
        header.addStretch(1)
        outer.addWidget(self.header)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("page_scroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)

        self.body = QWidget(self.scroll)
        self.body.setObjectName("page_body")
        body_outer = QHBoxLayout(self.body)
        body_outer.setContentsMargins(0, 0, 0, 0)
        body_outer.setSpacing(0)
        body_outer.addStretch(1)

        self.content = QWidget(self.body)
        self.content.setObjectName("page_content")
        # A fixed, recomputed width keeps the column centred: a max-width plus
        # stretch factors leaves the leftover space on one side instead.
        self.content.setFixedWidth(880)
        self.content.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(24, 16, 24, 32)
        self.content_layout.setSpacing(16)
        body_outer.addWidget(self.content, 0, Qt.AlignmentFlag.AlignTop)
        body_outer.addStretch(1)
        self.scroll.setWidget(self.body)
        self.scroll.viewport().installEventFilter(self)
        self.MAX_CONTENT_WIDTH = 880

        self.apply_theme("Dark")

    # ------------------------------------------------------------------
    def set_crumb(self, text):
        self.crumb_current.setText(str(text or ""))
        self.crumb_current.setVisible(bool(text))
        self.crumb_sep.setVisible(bool(text))

    def add_widget(self, widget, stretch=0):
        self.content_layout.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout):
        self.content_layout.addLayout(layout)
        return layout

    def add_stretch(self):
        self.content_layout.addStretch(1)

    def scroll_to_top(self):
        self.scroll.verticalScrollBar().setValue(0)

    def eventFilter(self, obj, event):  # noqa: N802 - Qt override
        if obj is self.scroll.viewport() and event.type() == event.Type.Resize:
            # Hysteresis: a fixed width can add/remove the vertical scrollbar,
            # which changes the viewport by a few pixels and would otherwise
            # make the column oscillate. Ignore sub-12px wobble.
            width = min(self.MAX_CONTENT_WIDTH, max(320, obj.width() - 8))
            if abs(self.content.width() - width) >= 12:
                self.content.setFixedWidth(width)
        return super(PageShell, self).eventFilter(obj, event)

    def apply_theme(self, theme_name):
        tokens = current_tokens()
        self.btn_back.setIcon(qta.icon("fa5s.arrow-left", color=tokens["text_secondary"]))
        self.crumb_sep.setPixmap(
            qta.icon("fa5s.chevron-right", color=tokens["text_muted"]).pixmap(10, 10)
        )
