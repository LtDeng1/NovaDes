# -*- coding: utf-8 -*-
"""Composer for the AI assistant column: one rounded surface with a toolbar."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
)
import qtawesome as qta

from ..agent.reasoning import label_for
from ..theme import tokens_for
from .ai_context_chip import ContextStatsChip


class AIInputCard(QFrame):
    """ZCode-style prompt surface: context chip, editor and bottom toolbar."""

    def __init__(self, parent=None):
        super(AIInputCard, self).__init__(parent)
        self.setObjectName("ai_card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._theme = "Dark"
        self._tokens = tokens_for("Dark")
        self._busy = False
        self._model_full = "配置模型 ▾"
        self._effort_label = ""

        card_layout = QVBoxLayout(self)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)
        card_layout.addWidget(self._build_inner_box())

        self.text_input.installEventFilter(self)
        self.apply_theme("Dark")

    def _build_inner_box(self):
        self.inner_box = QFrame(self)
        self.inner_box.setObjectName("inner_box")
        self.inner_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.inner_box.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        layout = QVBoxLayout(self.inner_box)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        layout.addLayout(self._build_context_row())
        layout.addWidget(self._build_text_input())
        layout.addLayout(self._build_bottom_bar())
        return self.inner_box

    def _build_context_row(self):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        self.btn_project = QPushButton("选择项目 ▾", self.inner_box)
        self.btn_project.setObjectName("ai_context_chip")
        self.btn_project.setIconSize(QSize(12, 12))
        self.btn_project.setFixedHeight(24)
        self.btn_project.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_project.setToolTip("选择关联的工程项目")
        self.btn_project.setMaximumWidth(200)
        # Let the project chip yield room to the running clock; Qt clips the
        # name instead of forcing the whole assistant column wider.
        self.btn_project.setMinimumWidth(120)
        row.addWidget(self.btn_project)

        # ZCode keeps the running duration in the composer itself, next to the
        # context chip, so the reader never has to look at a header to know a
        # long tool round is still alive.
        self.working_label = QLabel(self.inner_box)
        self.working_label.setObjectName("ai_working")
        self.working_label.hide()
        row.addWidget(self.working_label)
        row.addStretch()
        return row

    def set_working_text(self, text):
        """Shows or hides the ``工作中 1 分 20 秒`` line above the editor."""
        text = text or ""
        self.working_label.setText(text)
        self.working_label.setVisible(bool(text))

    def _build_text_input(self):
        self.text_input = QTextEdit(self.inner_box)
        self.text_input.setObjectName("ai_input")
        self.text_input.setPlaceholderText(
            "描述建模需求，使用 @ 引用工作区文件；Enter 发送，Shift+Enter 换行"
        )
        self.text_input.setAcceptRichText(False)
        self.text_input.setMinimumHeight(56)
        self.text_input.setMaximumHeight(132)
        self.text_input.setFixedHeight(56)
        self.text_input.textChanged.connect(self._adjust_height)
        return self.text_input

    def _build_bottom_bar(self):
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(4)

        bar.addWidget(
            self._icon_button("fa5s.plus", "添加附件或 CAD 模型上下文", "btn_plus")
        )
        bar.addWidget(
            self._text_button(
                "变更前确认 ▾",
                "fa5.hand-paper",
                "代码变更前是否需人工确认",
                "btn_confirm",
            )
        )
        bar.addStretch()

        # The thinking-level chip used to occupy this slot; context usage is
        # the per-run readout that belongs beside the model controls.
        self.btn_context = ContextStatsChip(self.inner_box)
        bar.addWidget(self.btn_context)
        model_btn = self._text_button(
            "配置模型 ▾", "fa5s.microchip", "选择使用的模型引擎", "btn_model"
        )
        # Keep the layout's hard minimum small; the text is elided to whatever
        # width the card can spare instead of pinning the composer open.
        model_btn.setMinimumWidth(60)
        bar.addWidget(model_btn)
        bar.addWidget(
            self._icon_button("fa5s.microphone", "语音输入（即将支持）", "btn_mic")
        )
        bar.addWidget(self._send_button())
        return bar

    def _icon_button(self, icon_name, tooltip, attr):
        btn = QPushButton(self.inner_box)
        btn.setObjectName("ai_icon_button")
        btn.setIconSize(QSize(14, 14))
        btn.setFixedSize(26, 26)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tooltip)
        setattr(self, attr, btn)
        return btn

    def _text_button(self, text, icon_name, tooltip, attr):
        btn = QPushButton(text, self.inner_box)
        btn.setObjectName("ai_chip")
        btn.setIconSize(QSize(12, 12))
        btn.setFixedHeight(26)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tooltip)
        setattr(self, attr, btn)
        return btn

    def _send_button(self):
        btn = QPushButton(self.inner_box)
        btn.setObjectName("ai_send_button")
        btn.setProperty("active", False)
        btn.setIconSize(QSize(15, 15))
        btn.setFixedSize(32, 32)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip("发送指令 (Enter)")
        self.btn_send = btn
        return btn

    # ------------------------------------------------------------------
    # Behaviour
    # ------------------------------------------------------------------
    def _adjust_height(self):
        doc_height = self.text_input.document().size().height()
        height = max(56, min(132, int(doc_height) + 14))
        if self.text_input.height() != height:
            self.text_input.setFixedHeight(height)
        active = self._busy or bool(self.text_input.toPlainText().strip())
        if bool(self.btn_send.property("active")) != active:
            self.btn_send.setProperty("active", active)
            self._repolish(self.btn_send)
        self._sync_send_icon()

    def set_busy(self, busy):
        """Turns the send button into a stop button while a run is active."""
        self._busy = bool(busy)
        self.btn_send.setToolTip("停止生成 (Esc)" if self._busy else "发送指令 (Enter)")
        self.btn_send.setProperty("active", self._busy or self._has_text())
        self._repolish(self.btn_send)
        self._sync_send_icon()
        if not self._busy:
            self.set_working_text("")

    def _has_text(self):
        return bool(self.text_input.toPlainText().strip())

    def resizeEvent(self, event):
        super(AIInputCard, self).resizeEvent(event)
        if not hasattr(self, "btn_model"):
            return
        # The chip drops its word before the bar starts clipping buttons; the
        # percentage still says how full the context window is.
        self.btn_context.set_compact(self.width() < 430)
        self._sync_model_chip()
        self._adjust_height()

    def eventFilter(self, obj, event):
        if obj is self.text_input and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            focused = event.type() == QEvent.Type.FocusIn
            self.inner_box.setProperty("focused", focused)
            self._repolish(self.inner_box)
        return super(AIInputCard, self).eventFilter(obj, event)

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _sync_send_icon(self):
        if self._busy:
            self.btn_send.setIcon(
                qta.icon("fa5s.stop", color=self._tokens["on_accent"])
            )
            return
        active = bool(self.btn_send.property("active"))
        color = self._tokens["on_accent"] if active else self._tokens["text_muted"]
        self.btn_send.setIcon(qta.icon("fa5s.arrow-up", color=color))

    def apply_theme(self, theme_name):
        """Recolours icons after a theme switch."""
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self._tokens = tokens
        self.btn_project.setIcon(
            qta.icon("fa5s.folder", color=tokens["text_secondary"])
        )
        for btn, name in (
            (self.btn_plus, "fa5s.plus"),
            (self.btn_mic, "fa5s.microphone"),
            (self.btn_model, "fa5s.microchip"),
        ):
            btn.setIcon(qta.icon(name, color=tokens["text_muted"]))
        confirm_color = (
            tokens["warning"] if "自动" in self.btn_confirm.text() else tokens["success"]
        )
        self.btn_confirm.setIcon(
            qta.icon("fa5.hand-paper", color=confirm_color)
        )
        self.btn_context.apply_theme(theme_name)
        self._sync_send_icon()
        self._adjust_height()

    # ------------------------------------------------------------------
    # Model / thinking labels
    # ------------------------------------------------------------------
    def bind_context(self, controller):
        """Points the context readout at the presenter's controller."""
        self.btn_context.bind(controller)

    def set_model_text(self, text):
        """Stores the full model label and elides it to the current width."""
        self._model_full = text or "配置模型 ▾"
        self._sync_model_chip()
        self.btn_context.refresh()

    def _sync_model_chip(self):
        metrics = self.btn_model.fontMetrics()
        context_width = self.btn_context.sizeHint().width()
        # 208px covers the fixed buttons, spacing and margins; the context
        # chip takes the rest of the budget before the model label gets any.
        available = max(60, min(190, self.width() - 208 - context_width))
        # The button's size hint follows its text, so cap it explicitly;
        # otherwise a long model name pushes the mic/send buttons out of the
        # card at the default 340px panel width.
        self.btn_model.setMaximumWidth(available)
        full = self._model_full or "配置模型 ▾"
        base = full[:-2] if full.endswith(" ▾") else full
        suffix = " · {}".format(self._effort_label) if self._effort_label else ""
        self.btn_model.setToolTip(
            "选择使用的模型引擎\n当前：{}{}".format(base, suffix)
        )
        tail = suffix + " ▾"
        # Elide only the model name so the effort state remains readable even
        # when the composer is narrow and the name has to be shortened.
        text_width = max(30, available - 32)
        base_width = max(24, text_width - metrics.horizontalAdvance(tail))
        base = metrics.elidedText(base, Qt.TextElideMode.ElideRight, base_width)
        self.btn_model.setText(base + tail)

    def set_thought(self, levels, value):
        """Appends the thinking level to the model label."""
        self._effort_label = (
            label_for(value) if levels and str(value or "").strip() else ""
        )
        self._sync_model_chip()
