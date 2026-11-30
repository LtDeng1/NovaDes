# -*- coding: utf-8 -*-
"""Human approval dialog for write/execute agent tool calls."""
from __future__ import annotations

import difflib
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)
import qtawesome as qta

from ..theme import current_theme, tokens_for

_DIFF_LIMIT = 24_000
_RISK_LABELS = {
    "read": "只读",
    "write": "写入",
    "execute": "执行",
    "destructive": "危险操作",
}
_WRITE_TOOLS = {"write_code", "write_and_run"}
_FILE_TOOLS = {"write_text_file"}
_EDIT_FILE_TOOLS = {"edit_text_file"}


def _diff(old: str, new: str) -> str:
    if old == new:
        return "脚本内容没有变化。"
    lines = difflib.unified_diff(
        old.splitlines(),
        new.splitlines(),
        fromfile="当前脚本",
        tofile="AI 修改后的脚本",
        lineterm="",
        n=3,
    )
    text = "\n".join(lines)
    if len(text) > _DIFF_LIMIT:
        text = text[:_DIFF_LIMIT] + "\n...[差异过长，已截断]"
    return text or "（没有可显示的差异）"


class ApprovalDialog(QDialog):
    def __init__(self, parent, request: dict, current_code: str = ""):
        super(ApprovalDialog, self).__init__(parent)
        self.request = request or {}
        self.approved = False
        self.setWindowTitle("确认 CAD 操作")
        self.setModal(True)
        self.resize(720, 540)
        self._theme = "Dark"

        call = self.request.get("call") or {}
        spec = self.request.get("spec") or {}
        self.tool_name = str(call.get("name") or "unknown")
        self.arguments = call.get("arguments") or {}
        if not isinstance(self.arguments, dict):
            self.arguments = {"value": self.arguments}
        risk = str(spec.get("risk") or "execute")
        description = str(spec.get("description") or "")
        risk_label = _RISK_LABELS.get(risk, risk)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(20, 20)
        header.addWidget(self.icon_label, 0, Qt.AlignTop)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("AI 准备执行 CAD 操作", self)
        title.setObjectName("approval_title")
        title_box.addWidget(title)
        tool = QLabel("{}  ·  {}".format(self.tool_name, risk_label), self)
        tool.setObjectName("approval_tool")
        title_box.addWidget(tool)
        header.addLayout(title_box, 1)
        layout.addLayout(header)

        if description:
            hint = QLabel(description, self)
            hint.setObjectName("approval_hint")
            hint.setWordWrap(True)
            layout.addWidget(hint)

        summary = QLabel(self._summary(), self)
        summary.setObjectName("approval_tool")
        summary.setWordWrap(True)
        layout.addWidget(summary)
        self.execution_note = QLabel(self)
        self.execution_note.setObjectName("approval_hint")
        self.execution_note.setTextFormat(Qt.PlainText)
        self.execution_note.setWordWrap(True)
        self.execution_note.hide()
        layout.addWidget(self.execution_note)

        self.preview = QPlainTextEdit(self)
        self.preview.setObjectName("approval_diff")
        self.preview.setReadOnly(True)
        self.preview.setPlainText(self._preview(current_code))
        layout.addWidget(self.preview, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        note = QLabel("只允许你确认过的操作；拒绝后模型会收到取消结果。", self)
        note.setObjectName("approval_hint")
        note.setWordWrap(True)
        footer.addWidget(note, 1)

        self.btn_deny = QPushButton("拒绝", self)
        self.btn_deny.setObjectName("diagnostic_button")
        self.btn_deny.setCursor(Qt.PointingHandCursor)
        self.btn_deny.clicked.connect(self.reject)
        footer.addWidget(self.btn_deny)

        self.btn_allow = QPushButton(self._allow_text(), self)
        self.btn_allow.setObjectName("diagnostic_primary")
        self.btn_allow.setCursor(Qt.PointingHandCursor)
        self.btn_allow.clicked.connect(self._accept)
        footer.addWidget(self.btn_allow)
        layout.addLayout(footer)

        # Safe default: Enter rejects rather than silently approving a write.
        self.btn_deny.setDefault(True)
        self.btn_allow.setDefault(False)
        self.apply_theme(current_theme())

    # ------------------------------------------------------------------
    def set_execution_note(self, text: str) -> None:
        self.execution_note.setText(text)
        self.execution_note.setVisible(bool(text))

    def _summary(self) -> str:
        if self.tool_name in _WRITE_TOOLS:
            code = str(self.arguments.get("code") or "")
            summary = str(self.arguments.get("summary") or "")
            text = "将要写入 {} 行代码".format(code.count("\n") + 1 if code else 0)
            if summary:
                text += "：{}".format(summary)
            return text
        if self.tool_name == "run_current_script":
            return "将直接运行编辑器中当前的 Python 脚本。"
        if self.tool_name == "export_model":
            return "将把当前模型导出为 {} 文件。".format(
                self.arguments.get("format") or "?"
            )
        if self.tool_name in _FILE_TOOLS:
            return "将写入工作区文件：{}".format(self.arguments.get("path") or "?")
        if self.tool_name in _EDIT_FILE_TOOLS:
            return "将精确编辑工作区文件：{}".format(
                self.arguments.get("path") or "?"
            )
        return "工具参数：{}".format(
            json.dumps(self.arguments, ensure_ascii=False)[:600]
        )

    def _preview(self, current_code: str) -> str:
        if self.tool_name in _WRITE_TOOLS:
            proposed = str(self.arguments.get("code") or "")
            return _diff(current_code or "", proposed)
        if self.tool_name == "run_current_script":
            return "当前脚本：\n\n" + (current_code or "（编辑器为空）")
        if self.tool_name in _FILE_TOOLS:
            return "文件：{}\n\n{}".format(
                self.arguments.get("path") or "?",
                str(self.arguments.get("content") or "")[:_DIFF_LIMIT],
            )
        if self.tool_name in _EDIT_FILE_TOOLS:
            return "文件：{}\n\n将删除：\n{}\n\n将写入：\n{}".format(
                self.arguments.get("path") or "?",
                str(self.arguments.get("old_string") or "")[:_DIFF_LIMIT],
                str(self.arguments.get("new_string") or "")[:_DIFF_LIMIT],
            )
        if self.tool_name == "export_model":
            return "格式：{}\n路径：{}".format(
                self.arguments.get("format") or "?",
                self.arguments.get("path") or "（工作区默认路径）",
            )
        return json.dumps(self.arguments, ensure_ascii=False, indent=2)[:_DIFF_LIMIT]

    def _allow_text(self) -> str:
        if (
            self.tool_name in _WRITE_TOOLS
            or self.tool_name in _FILE_TOOLS
            or self.tool_name in _EDIT_FILE_TOOLS
        ):
            return "允许写入"
        if self.tool_name == "export_model":
            return "允许导出"
        return "允许执行"

    def _accept(self) -> None:
        self.approved = True
        self.accept()

    # ------------------------------------------------------------------
    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.icon_label.setPixmap(
            qta.icon("fa5s.shield-alt", color=tokens["warning"]).pixmap(20, 20)
        )
        self.btn_allow.setIcon(
            qta.icon("fa5s.check", color=tokens["on_accent"])
        )
        self.btn_deny.setIcon(
            qta.icon("fa5s.times", color=tokens["text_secondary"])
        )
