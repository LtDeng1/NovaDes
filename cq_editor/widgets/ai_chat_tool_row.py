# -*- coding: utf-8 -*-
"""ZCode-style single-line tool summary rows with a collapsible result."""

from __future__ import annotations

import json

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import tokens_for
from .elided_label import ElidedLabel

TOOL_LABELS = {
    "get_workspace_state": "读取工作区",
    "get_editor_code": "读取脚本",
    "write_code": "写入脚本",
    "edit_code": "精确编辑脚本",
    "write_and_run": "写入并运行脚本",
    "run_current_script": "运行当前脚本",
    "get_runtime_error": "读取运行错误",
    "get_model_objects": "读取模型对象",
    "export_model": "导出模型",
    "list_files": "浏览工作区",
    "read_file": "读取文件",
    "search_text": "搜索工作区",
    "write_text_file": "写入文本文件",
    "edit_text_file": "精确编辑文本文件",
    "read_artifact": "读取完整结果",
    "update_plan": "更新任务计划",
    "list_checkpoints": "查看检查点",
    "restore_checkpoint": "恢复检查点",
}

_TOOL_ICONS = {
    "get_workspace_state": "fa5s.sitemap",
    "get_editor_code": "fa5s.file-code",
    "write_code": "fa5s.pen",
    "edit_code": "fa5s.pen-fancy",
    "write_and_run": "fa5s.play",
    "run_current_script": "fa5s.play",
    "get_runtime_error": "fa5s.bug",
    "get_model_objects": "fa5s.cubes",
    "export_model": "fa5s.file-export",
    "list_files": "fa5s.folder-open",
    "read_file": "fa5s.file-alt",
    "search_text": "fa5s.search",
    "write_text_file": "fa5s.file-signature",
    "edit_text_file": "fa5s.pen-fancy",
    "read_artifact": "fa5s.file-download",
    "update_plan": "fa5s.tasks",
    "list_checkpoints": "fa5s.history",
    "restore_checkpoint": "fa5s.undo-alt",
}

_STATE_STYLE = {
    "pending": "等待执行",
    "running": "执行中…",
    "done": "完成",
    "error": "失败",
    "denied": "已拒绝",
    "history": "历史记录",
}
_DETAIL_LIMIT = 20_000
_DISPLAY_DIGITS = 6


def _display_numbers(value):
    """Rounds floats for the expanded tool row; the model still sees raw data."""
    if isinstance(value, float):
        return round(value, _DISPLAY_DIGITS)
    if isinstance(value, dict):
        return {key: _display_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_display_numbers(item) for item in value]
    return value


def _pretty(content: str, tool_name: str = "") -> str:
    text = content or ""
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        payload = None
    if tool_name == "update_plan" and isinstance(payload, dict):
        # ZCode renders the plan as a step list, not as raw JSON: the ✓/▸/○
        # text the tool returns is already that list in plain form.
        plan = payload.get("plan")
        if isinstance(plan, str) and plan.strip():
            return plan
    if payload is not None:
        text = json.dumps(
            _display_numbers(payload), ensure_ascii=False, indent=2
        )
    if len(text) > _DETAIL_LIMIT:
        text = text[:_DETAIL_LIMIT] + "\n...[已截断]"
    return text


class ToolEventRow(QWidget):
    """One tool invocation: 16px icon, semantic label, status, expandable result."""

    def __init__(self, call_id: str, name: str, parent=None):
        super(ToolEventRow, self).__init__(parent)
        self.call_id = call_id
        self.tool_name = name
        self._theme = "Dark"
        self._state = "pending"
        self._headline = ""
        self._hover = False
        self._label = TOOL_LABELS.get(name, name or "工具")

        self.setObjectName("chat_tool_row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 2, 0, 2)
        outer.setSpacing(4)

        header = QWidget(self)
        header.setObjectName("chat_tool_header")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.icon_label = QLabel(header)
        self.icon_label.setFixedSize(16, 16)
        self.icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.title_label = ElidedLabel("", header)
        self.title_label.setObjectName("chat_tool_title")
        self.title_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        row.addWidget(self.title_label, stretch=1)

        self.status_label = QLabel(header)
        self.status_label.setObjectName("chat_tool_status")
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
        )
        self.status_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.status_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_detail = QToolButton(header)
        self.btn_detail.setObjectName("chat_tool_toggle")
        self.btn_detail.setCheckable(True)
        self.btn_detail.setFixedSize(20, 20)
        self.btn_detail.setIconSize(QSize(12, 12))
        self.btn_detail.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_detail.setToolTip("查看工具返回内容")
        self.btn_detail.toggled.connect(self._toggle_detail)
        self.btn_detail.hide()
        row.addWidget(self.btn_detail, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(header)

        self.detail_view = QPlainTextEdit(self)
        self.detail_view.setObjectName("chat_tool_detail")
        self.detail_view.setReadOnly(True)
        self.detail_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.detail_view.setTabChangesFocus(True)
        self.detail_view.hide()
        outer.addWidget(self.detail_view)

        # Re-hide after the layout is built: inserting the header can otherwise
        # clear the explicit hidden flag and paint an empty chevron.
        self.btn_detail.setVisible(False)
        self.apply_theme(self._theme)
        self.set_state("pending")

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    def set_state(self, state: str, content: str | None = None, headline: str = "") -> None:
        self._state = state if state in _STATE_STYLE else "pending"
        if headline:
            self._headline = headline
        self.status_label.setText(_STATE_STYLE[self._state])
        self.status_label.setProperty("state", self._state)
        self._sync_status_width()
        self._repolish(self.status_label)
        self._sync_title()
        self._sync_icon()
        if content is not None:
            if not content.strip():
                content = "（没有返回内容）"
            self.detail_view.setPlainText(_pretty(content, self.tool_name))
            self._fit_detail_height()
            self.btn_detail.show()
            self._sync_chevron()
            if self._state in ("error", "denied"):
                self.btn_detail.setChecked(True)

    def _sync_status_width(self) -> None:
        # QLabel's sizeHint can be a pixel narrower than the text advance,
        # which clips the final glyph of "执行中…".
        text = self.status_label.text()
        width = self.status_label.fontMetrics().horizontalAdvance(text) + 8
        self.status_label.setMinimumWidth(width)

    def _sync_title(self) -> None:
        title = self._label
        if self._headline:
            title = "{} · {}".format(title, self._headline)
        self.title_label.setText(title)
        tooltip = self._label
        if self.tool_name:
            tooltip += "  ·  " + self.tool_name
        if self._headline:
            tooltip += "\n" + self._headline
        self.title_label.setToolTip(tooltip)
        self.setToolTip(tooltip)

    def _sync_icon(self) -> None:
        color = tokens_for(self._theme)["text" if self._hover else "text_muted"]
        name = _TOOL_ICONS.get(self.tool_name, "fa5s.wrench")
        self.icon_label.setPixmap(qta.icon(name, color=color).pixmap(16, 16))

    def _sync_chevron(self) -> None:
        expanded = self.btn_detail.isChecked()
        name = "fa5s.chevron-down" if expanded else "fa5s.chevron-right"
        self.btn_detail.setIcon(
            qta.icon(name, color=tokens_for(self._theme)["text_muted"])
        )

    # ------------------------------------------------------------------
    # Interaction / theme
    # ------------------------------------------------------------------
    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._set_hover(True)
        super(ToolEventRow, self).enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._set_hover(False)
        super(ToolEventRow, self).leaveEvent(event)

    def _set_hover(self, hover: bool) -> None:
        self._hover = bool(hover)
        self.title_label.setProperty("hover", self._hover)
        self._repolish(self.title_label)
        self._sync_icon()

    def _fit_detail_height(self) -> None:
        viewport_width = self.detail_view.viewport().width()
        if viewport_width <= 0:
            viewport_width = max(120, self.width() - 12)
        document = self.detail_view.document()
        document.setTextWidth(viewport_width)
        # QPlainTextDocumentLayout reports ``documentSize`` in blocks, not
        # pixels, so its height is the block count and a three-line result got
        # a 3px box.  Measure the wrapped blocks directly instead.
        blocks = document.blockCount()
        spacing = self.detail_view.fontMetrics().lineSpacing()
        target = max(42, min(170, blocks * spacing + 20))
        if self.detail_view.height() != target:
            self.detail_view.setFixedHeight(target)

    def _toggle_detail(self, checked: bool) -> None:
        self.detail_view.setVisible(bool(checked))
        if checked:
            self._fit_detail_height()
        self._sync_chevron()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super(ToolEventRow, self).showEvent(event)
        self._sync_status_width()
        if not self.detail_view.isHidden():
            self._fit_detail_height()

    def changeEvent(self, event):  # noqa: N802 - Qt override
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._sync_status_width()
        super(ToolEventRow, self).changeEvent(event)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super(ToolEventRow, self).resizeEvent(event)
        if not self.detail_view.isHidden():
            self._fit_detail_height()

    @staticmethod
    def _repolish(widget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self._sync_status_width()
        self._sync_icon()
        self._sync_chevron()
