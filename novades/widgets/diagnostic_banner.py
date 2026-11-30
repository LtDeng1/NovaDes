# -*- coding: utf-8 -*-
"""Human-readable runtime-error strip shown above the 3D viewport.

Raw Python tracebacks belong in the advanced diagnostics pane. This widget is
the standard-mode surface for a failed script: one sentence, one line number,
and direct actions to inspect or hand the error to the assistant.
"""

from traceback import extract_tb, format_exception

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import tokens_for

# The debugger compiles scripts with this synthetic filename; syntax errors use
# the same marker. Frames from build123d itself are intentionally skipped.
_USER_FRAME_MARKERS = ("<novades-string>", "<string>")
_MAX_TITLE = 130
_MAX_SNIPPET = 90


def _one_line(text, limit):
    """Collapses whitespace and elides ``text`` to ``limit`` characters."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _summary(exc_info):
    """Returns ``ExceptionType: message`` without a trailing newline."""
    try:
        type_name = exc_info[0].__name__
        exc = exc_info[1]
        message = " ".join(str(exc or "").splitlines()[:1]).strip()
        # SyntaxError's str() repeats the synthetic filename; the banner
        # already shows the failing line right below the title.
        if isinstance(exc, SyntaxError):
            message = exc.msg
        return "{}: {}".format(type_name, message) if message else type_name
    except Exception:
        return "运行脚本时发生未知错误"


def _locate_user_frame(exc_info, code):
    """Finds the most relevant user-script line and source snippet."""
    exc = exc_info[1]
    line_no = getattr(exc, "lineno", 0) or 0
    snippet = (getattr(exc, "text", "") or "").strip()

    if exc_info[2] is not None:
        try:
            frames = list(extract_tb(exc_info[2]))
        except Exception:
            frames = []
        for frame in reversed(frames):
            if any(marker in frame.filename for marker in _USER_FRAME_MARKERS):
                line_no = frame.lineno
                snippet = (frame.line or "").strip()
                break

    if not snippet and line_no and code:
        lines = code.splitlines()
        if 0 < line_no <= len(lines):
            snippet = lines[line_no - 1].strip()
    return line_no, snippet


class DiagnosticBanner(QFrame):
    """Inline error card for standard mode."""

    viewCodeRequested = Signal(int)
    showDetailsRequested = Signal()
    askAiRequested = Signal()

    def __init__(self, parent=None):
        super(DiagnosticBanner, self).__init__(parent)
        self.setObjectName("diagnostic_banner")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._theme = "Dark"
        self._exc_info = None
        self._code = ""
        self._line = 0
        self._summary = ""
        self._detail = ""

        self._build_ui()
        self.apply_theme("Dark")
        self.hide()

    def _build_ui(self):
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 8, 7)
        row.setSpacing(8)

        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(16, 16)
        row.addWidget(self.icon_label, 0, Qt.AlignVCenter)

        text_box = QWidget(self)
        text_layout = QVBoxLayout(text_box)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(1)

        self.title_label = QLabel(text_box)
        self.title_label.setObjectName("diagnostic_title")
        self.title_label.setTextFormat(Qt.PlainText)
        self.title_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text_layout.addWidget(self.title_label)

        self.detail_label = QLabel(text_box)
        self.detail_label.setObjectName("diagnostic_detail")
        self.detail_label.setTextFormat(Qt.PlainText)
        self.detail_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text_layout.addWidget(self.detail_label)

        row.addWidget(text_box, 1)

        self.btn_code = self._make_button("查看代码", "diagnostic_button")
        self.btn_code.setToolTip("在代码编辑器中定位到出错行")
        self.btn_code.clicked.connect(lambda: self.viewCodeRequested.emit(self._line))
        row.addWidget(self.btn_code)

        self.btn_ai = self._make_button("AI 分析", "diagnostic_primary")
        self.btn_ai.setToolTip("把错误上下文加入 AI 对话")
        self.btn_ai.clicked.connect(lambda: self.askAiRequested.emit())
        row.addWidget(self.btn_ai)

        self.btn_details = self._make_button("原始堆栈", "diagnostic_button")
        self.btn_details.setToolTip("打开高级模式并显示原始异常堆栈")
        self.btn_details.clicked.connect(lambda: self.showDetailsRequested.emit())
        row.addWidget(self.btn_details)

        self.btn_close = QPushButton(self)
        self.btn_close.setObjectName("diagnostic_close")
        self.btn_close.setFixedSize(22, 22)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setToolTip("关闭诊断提示")
        self.btn_close.clicked.connect(self.clear_error)
        row.addWidget(self.btn_close, 0, Qt.AlignVCenter)

    def _make_button(self, text, object_name):
        button = QPushButton(text, self)
        button.setObjectName(object_name)
        button.setCursor(Qt.PointingHandCursor)
        button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        return button

    # ------------------------------------------------------------------
    # Content
    # ------------------------------------------------------------------
    def show_error(self, exc_info, code):
        """Shows a compact explanation for ``exc_info``."""
        if not exc_info:
            self.clear_error()
            return

        self._exc_info = exc_info
        self._code = code or ""
        self._summary = _summary(exc_info)
        self._line, snippet = _locate_user_frame(exc_info, self._code)

        if self._line:
            detail = "第 {} 行".format(self._line)
        else:
            detail = "运行脚本时出错"
        if snippet:
            detail += " · " + _one_line(snippet, _MAX_SNIPPET)
        self._detail = detail

        self.title_label.setText("运行失败：" + _one_line(self._summary, _MAX_TITLE))
        self.title_label.setToolTip(self._summary)
        self.detail_label.setText(detail)
        self.detail_label.setToolTip("点击“原始堆栈”查看完整异常信息")
        self.btn_code.setEnabled(bool(self._line))
        self.show()

    def clear_error(self):
        """Hides the card and forgets the current error."""
        self._exc_info = None
        self._code = ""
        self._line = 0
        self._summary = ""
        self._detail = ""
        self.title_label.clear()
        self.detail_label.clear()
        self.hide()

    def has_error(self):
        return self._exc_info is not None

    def error_context(self):
        """Returns ``(summary, detail, code, traceback_text)`` for the assistant."""
        return self._summary, self._detail, self._code, self.full_traceback()

    def full_traceback(self):
        if not self._exc_info:
            return ""
        try:
            return "".join(format_exception(*self._exc_info))
        except Exception:
            return self._summary

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.icon_label.setPixmap(
            qta.icon("fa5s.exclamation-triangle", color=tokens["danger"]).pixmap(16, 16)
        )
        self.btn_code.setIcon(
            qta.icon("fa5s.code", color=tokens["text_secondary"])
        )
        self.btn_ai.setIcon(qta.icon("fa5s.robot", color=tokens["on_accent"]))
        self.btn_details.setIcon(
            qta.icon("fa5s.list-ul", color=tokens["text_secondary"])
        )
        self.btn_close.setIcon(
            qta.icon("fa5s.times", color=tokens["text_muted"])
        )
