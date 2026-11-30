# -*- coding: utf-8 -*-
"""Per-row wrapper that applies a top gap inside the conversation stream.

Split out of ``ai_chat_view`` so the reasoning mixin can create rows too
without importing the view (which imports it back).
"""

from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

# ZCode keeps a lane on the left edge for the turn navigator.  The panel here is
# far narrower than ZCode's 864px breakpoint, so the lane is 34px rather than
# 48px — still wide enough for the focused tick, which scales to 2.6× of 12px.
LEFT_GUTTER = 34


class RowHost(QWidget):
    """Applies a per-row top gap so the stream can vary spacing like ZCode."""

    def __init__(self, content, top_gap, parent=None):
        super(RowHost, self).__init__(parent)
        self.setObjectName("chat_row_host")
        # Rows must keep their natural height.  A default Preferred policy lets
        # the vertical layout hand surplus space to whichever row comes first,
        # which spread a five-row conversation across the whole panel.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.content = content
        layout = QVBoxLayout(self)
        layout.setContentsMargins(LEFT_GUTTER, top_gap, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(content)

    def apply_theme(self, theme_name):
        applier = getattr(self.content, "apply_theme", None)
        if callable(applier):
            applier(theme_name)
