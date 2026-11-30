# -*- coding: utf-8 -*-
"""Provider detail pane for the model settings page.

Mirrors ZCode's ``InlineEditableProviderCard``: a header with the 20px logo, the
provider name and a ⋯ menu (重命名 / 删除) plus an enable switch, then the
connection fields (Base URL, API format), the API key, and the model list.
Values commit on edit rather than through a Save button, exactly like ZCode's
blur-commit fields.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ...agent.profiles import API_FORMAT_LABEL
from ...theme import tokens_for
from .controls import ApiKeyInput, FieldBlock, InputGroup
from .detail_header import DetailHeader
from .model_list import ModelList
from .reasoning_levels import ReasoningLevelEditor


class ProviderDetail(QWidget):
    """The right-hand pane: one provider's settings, committed as you type."""

    baseUrlCommitted = Signal(str)
    apiKeyCommitted = Signal(str)
    modelActivated = Signal(str)
    modelDeleted = Signal(str)
    modelEditRequested = Signal(str)
    modelAddRequested = Signal()
    renamed = Signal(str)
    deleteRequested = Signal()
    enabledChanged = Signal(bool)
    testRequested = Signal()
    reasoningLevelsChanged = Signal(list)

    def __init__(self, parent=None):
        super(ProviderDetail, self).__init__(parent)
        self.setObjectName("model_detail")
        self._theme = "Dark"
        self._profile = None
        self._editing_name = False

        column = QVBoxLayout(self)
        column.setContentsMargins(24, 20, 24, 24)
        column.setSpacing(16)

        # ----------------------------- header ---------------------------
        self.header = DetailHeader(self)
        self.header.renamed.connect(self.renamed.emit)
        self.header.deleteRequested.connect(self.deleteRequested.emit)
        self.header.enabledChanged.connect(self.enabledChanged.emit)
        column.addWidget(self.header)
        # Kept as attributes: the page and its tests address the header's
        # pieces directly (``detail.name``, ``detail.begin_rename``).
        self.logo = self.header.logo
        self.name = self.header.name
        self.name_edit = self.header.name_edit
        self.enabled_switch = self.header.enabled_switch
        self.btn_more = self.header.btn_more

        # --------------------------- connection -------------------------
        self.base_url = InputGroup(self)
        self.base_url.field.setPlaceholderText("https://api.example.com/v1")
        self.base_url.field.editingFinished.connect(self._commit_base_url)
        self.base_url_lock = QLabel(self.base_url)
        self.base_url_lock.setFixedSize(14, 14)
        self.base_url_lock.setToolTip("预置供应商的端点由预设固定")
        self.base_url.add_trailing(self.base_url_lock)
        column.addWidget(FieldBlock("Base URL", self.base_url, parent=self))

        # NovaDes speaks one wire format, so this is the read-only variant
        # ZCode shows for endpoints it cannot renegotiate: value + lock glyph.
        self.api_format = InputGroup(self)
        self.api_format.field.setText(API_FORMAT_LABEL)
        self.api_format.field.setReadOnly(True)
        self.api_format.field.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.api_format_lock = QLabel(self.api_format)
        self.api_format_lock.setFixedSize(14, 14)
        self.api_format_lock.setToolTip("NovaDes 仅支持 OpenAI Chat Completions")
        self.api_format.add_trailing(self.api_format_lock)
        column.addWidget(FieldBlock("接口格式", self.api_format, parent=self))

        # ---------------------------- api key ---------------------------
        self.api_key = ApiKeyInput(self)
        self.api_key.field.editingFinished.connect(self._commit_api_key)
        column.addWidget(FieldBlock("API Key", self.api_key, parent=self))

        # ---------------------------- models ----------------------------
        self.models = ModelList(self)
        self.models.activateRequested.connect(self.modelActivated.emit)
        self.models.deleteRequested.connect(self.modelDeleted.emit)
        self.models.editRequested.connect(self.modelEditRequested.emit)
        self.models.addRequested.connect(self.modelAddRequested.emit)
        column.addWidget(self.models)

        # ------------------------- thinking levels ----------------------
        self.reasoning = ReasoningLevelEditor(self)
        self.reasoning.levelsChanged.connect(self.reasoningLevelsChanged.emit)
        column.addWidget(FieldBlock("思考档位", self.reasoning, parent=self))

        # ----------------------------- test -----------------------------
        test_row = QHBoxLayout()
        test_row.setContentsMargins(0, 0, 0, 0)
        test_row.setSpacing(8)
        self.status = QLabel("", self)
        self.status.setObjectName("model_test_status")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        test_row.addWidget(self.status, 1)
        self.btn_test = QPushButton("测试连接", self)
        self.btn_test.setObjectName("model_secondary_button")
        self.btn_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_test.setFixedHeight(28)
        self.btn_test.clicked.connect(self.testRequested.emit)
        test_row.addWidget(self.btn_test)
        column.addLayout(test_row)

        column.addStretch(1)
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_profile(self, profile) -> None:
        self._profile = profile
        self.header.set_profile(profile)
        if profile is None:
            self.setEnabled(False)
            return
        self.setEnabled(True)
        blocked = self.base_url.field.blockSignals(True)
        self.base_url.field.setText(profile.base_url)
        self.base_url.field.blockSignals(blocked)
        blocked = self.api_key.field.blockSignals(True)
        self.api_key.field.setText(profile.api_key)
        self.api_key.field.blockSignals(blocked)
        self.models.set_models(profile.models, profile.current_model)
        self.reasoning.set_levels(profile.reasoning_levels)
        # ZCode's preset providers take their endpoint from the preset and show
        # it with a lock glyph instead of an editable field.
        locked = profile.is_preset
        self.base_url.field.setReadOnly(locked)
        # Read-only, not disabled: ZCode keeps the value at full contrast and
        # signals the lock with the trailing glyph instead of greying it out.
        self.base_url.field.setFocusPolicy(
            Qt.FocusPolicy.NoFocus if locked else Qt.FocusPolicy.StrongFocus
        )
        self.base_url_lock.setVisible(locked)
        self.btn_test.setEnabled(profile.ready)
        self.set_status("")

    def profile(self):
        return self._profile

    def commit_pending(self) -> None:
        """Commits edits the fields still hold before the pane switches away.

        A nav row is a plain frame, so clicking it does not take focus from a
        line edit and ``editingFinished`` never fires; without this the typed
        key or URL would be dropped on the floor when the selection changes.
        """
        if self._profile is None:
            return
        self._commit_base_url()
        self._commit_api_key()
        self.header.commit_pending()
        self.reasoning.commit_pending()

    def set_status(self, ok, message: str = "") -> None:
        self.status.setText(message)
        self.status.setProperty(
            "ok", "" if ok is None else ("true" if ok else "false")
        )
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # ------------------------------------------------------------------
    # Editing
    # ------------------------------------------------------------------
    def _commit_base_url(self) -> None:
        if self._profile is None or self._profile.is_preset:
            return
        value = self.base_url.field.text().strip()
        if value != self._profile.base_url:
            self.baseUrlCommitted.emit(value)

    def _commit_api_key(self) -> None:
        if self._profile is None:
            return
        value = self.api_key.field.text().strip()
        if value != self._profile.api_key:
            self.apiKeyCommitted.emit(value)

    def begin_rename(self) -> None:
        self.header.begin_rename()

    # ------------------------------------------------------------------
    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.header.apply_theme(theme_name)
        self.api_key.apply_theme(theme_name)
        self.models.apply_theme(theme_name)
        self.reasoning.apply_theme(theme_name)
        self.btn_test.setIcon(qta.icon("fa5s.plug", color=tokens["text_secondary"]))
        self.api_format_lock.setPixmap(
            qta.icon("fa5s.lock", color=tokens["text_muted"]).pixmap(12, 12)
        )
        self.base_url_lock.setPixmap(
            qta.icon("fa5s.lock", color=tokens["text_muted"]).pixmap(12, 12)
        )


__all__ = ["ProviderDetail"]
