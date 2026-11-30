# -*- coding: utf-8 -*-
"""Add a model (with catalogue fetch) or edit one model's request limits."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from ...agent.contracts import (
    DEFAULT_MAX_TOKENS,
    MAX_CONTEXT_WINDOW,
    MAX_MAX_TOKENS,
    ProviderConfig,
)
from ...agent.model_catalog import fetch_models
from ...agent.model_options import (
    INPUT_IMAGE,
    INPUT_TEXT,
    ModelOptions,
)
from ...agent.provider import ProviderError
from .controls import SectionLabel
from .form_base import _FormDialog


class ModelCatalogFetcher(QObject):
    """Runs the blocking catalogue request off the UI thread."""

    finished = Signal(bool, object, str)

    def __init__(self, config: ProviderConfig, parent=None):
        super(ModelCatalogFetcher, self).__init__(parent)
        self._config = config

    def run(self) -> None:
        try:
            self.finished.emit(True, fetch_models(self._config), "")
        except ProviderError as exc:
            self.finished.emit(False, [], str(exc))
        except Exception as exc:  # noqa: BLE001 - worker boundary
            self.finished.emit(False, [], "获取模型列表失败：{}".format(exc))


class _ModelDialog(_FormDialog):
    """Shared fields for adding and editing a model."""

    def __init__(
        self,
        parent,
        title,
        hint,
        model="",
        options=None,
        provider=None,
        existing=(),
        allow_fetch=False,
    ):
        super(_ModelDialog, self).__init__(parent, title, hint)
        self._provider = provider
        self._existing = {str(item) for item in existing}
        self._allow_fetch = bool(allow_fetch)
        self._remote = {}
        self._fetcher = None
        self._default_max_tokens = (
            options.max_tokens if options is not None else DEFAULT_MAX_TOKENS
        )
        self._model = model
        if self._allow_fetch:
            self._build_model_picker()
        else:
            self.model_field = self.add_field("模型名称", initial=model)
            self.model_field.setReadOnly(True)
        self.status = self.add_note("")
        self._build_options(options or ModelOptions())
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_model_picker(self) -> None:
        block = QVBoxLayout()
        block.setSpacing(4)
        block.addWidget(SectionLabel("模型名称", self))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.model_combo = QComboBox(self)
        self.model_combo.setEditable(True)
        self.model_combo.setFixedHeight(32)
        self.model_combo.lineEdit().setPlaceholderText("例如：glm-5.3，也可手动填写")
        self.model_combo.currentIndexChanged.connect(self._on_model_selected)
        row.addWidget(self.model_combo, 1)
        self.btn_fetch = QPushButton("获取可用模型", self)
        self.btn_fetch.setObjectName("model_secondary_button")
        self.btn_fetch.setFixedHeight(32)
        self.btn_fetch.clicked.connect(self._fetch_models)
        row.addWidget(self.btn_fetch)
        block.addLayout(row)
        self.body.addLayout(block)

    def _build_options(self, options: ModelOptions) -> None:
        self.context_window = self.add_int_field(
            "上下文窗口",
            0,
            MAX_CONTEXT_WINDOW,
            "tokens",
            options.context_window,
        )
        self.max_tokens = self.add_int_field(
            "最大输出 token",
            1,
            MAX_MAX_TOKENS,
            "tokens",
            options.max_tokens,
        )
        self.add_note(
            "上下文窗口填 0 表示沿用全局预算；输出上限包含思考与正文。"
        )
        block = QVBoxLayout()
        block.setSpacing(4)
        block.addWidget(SectionLabel("输入类型", self))
        row = QHBoxLayout()
        row.setSpacing(14)
        self.text_check = QCheckBox("文本", self)
        self.image_check = QCheckBox("图片", self)
        self.text_check.setChecked(INPUT_TEXT in options.input_types)
        self.image_check.setChecked(INPUT_IMAGE in options.input_types)
        self.text_check.toggled.connect(self._sync_ok)
        self.image_check.toggled.connect(self._sync_ok)
        row.addWidget(self.text_check)
        row.addWidget(self.image_check)
        row.addStretch(1)
        block.addLayout(row)
        self.body.addLayout(block)

    # ------------------------------------------------------------------
    # Fetching
    # ------------------------------------------------------------------
    def _fetch_models(self) -> None:
        if self._provider is None or not self._provider.base_url.strip():
            self._set_status("请先填写 Base URL。")
            return
        self.btn_fetch.setEnabled(False)
        self._set_status("正在获取可用模型…")
        fetcher = ModelCatalogFetcher(self._provider)
        self._fetcher = fetcher
        fetcher.finished.connect(self._on_fetched)
        threading.Thread(
            target=fetcher.run, name="model-catalog", daemon=True
        ).start()

    def _on_fetched(self, ok, models, error) -> None:
        self.btn_fetch.setEnabled(True)
        if not ok:
            self._set_status(error or "获取模型列表失败。")
            return
        available = [item for item in models if item.id not in self._existing]
        self._remote = {item.id: item for item in available}
        current = self.model_combo.currentText().strip()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for item in available:
            self.model_combo.addItem(item.id)
        if current:
            self.model_combo.setEditText(current)
        elif available:
            self.model_combo.setCurrentIndex(0)
        self.model_combo.blockSignals(False)
        if available:
            self._apply_remote(self.model_combo.currentText())
            self._set_status("获取到 {} 个可用模型。".format(len(available)))
        else:
            self._set_status("未获取到新模型，可手动填写模型名称。")

    def _on_model_selected(self, index: int) -> None:
        if index >= 0:
            self._apply_remote(self.model_combo.itemText(index))

    def _apply_remote(self, model: str) -> None:
        info = self._remote.get(model)
        if info is None:
            return
        if info.context_window:
            self.context_window.set_value(info.context_window)
        if info.max_tokens:
            self.max_tokens.set_value(info.max_tokens)
        if info.input_types:
            self.text_check.setChecked(INPUT_TEXT in info.input_types)
            self.image_check.setChecked(INPUT_IMAGE in info.input_types)
        self._sync_ok()

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------
    def model_id(self) -> str:
        if self._allow_fetch:
            return self.model_combo.currentText().strip()
        return self.model_field.text().strip()

    def options(self) -> ModelOptions:
        context = self.context_window.value()
        max_tokens = self.max_tokens.value()
        types = []
        if self.text_check.isChecked():
            types.append(INPUT_TEXT)
        if self.image_check.isChecked():
            types.append(INPUT_IMAGE)
        return ModelOptions(
            context_window=context if context is not None else 0,
            max_tokens=(
                max_tokens
                if max_tokens is not None
                else self._default_max_tokens
            ),
            input_types=types or [INPUT_TEXT],
        )

    def is_valid(self) -> bool:
        model = self.model_id()
        if not model:
            return False
        if self._allow_fetch and model in self._existing:
            return False
        return self.text_check.isChecked() or self.image_check.isChecked()

    def _accept_if_valid(self) -> None:
        if self.is_valid():
            self.accept()
            return
        self._set_status("请填写模型名称，且至少选择一种输入类型；不要重复添加已有模型。")

    def _sync_ok(self) -> None:
        self.btn_ok.setEnabled(
            self.text_check.isChecked() or self.image_check.isChecked()
        )

    def _set_status(self, text: str) -> None:
        if getattr(self, "status", None) is not None:
            self.status.setText(text)

    def apply_theme(self, theme_name: str) -> None:
        super(_ModelDialog, self).apply_theme(theme_name)
        self.context_window.apply_theme(theme_name)
        self.max_tokens.apply_theme(theme_name)


class AddModelDialog(_ModelDialog):
    """Add a model, optionally populated from the provider's ``/models``."""

    def __init__(self, parent=None, existing=(), provider=None):
        super(AddModelDialog, self).__init__(
            parent,
            "添加模型",
            "可自动获取端点模型，也可以手动填写 id；"
            "默认上下文 500K、输出 256K，每个模型独立保存。",
            options=ModelOptions(),
            provider=provider,
            existing=existing,
            allow_fetch=True,
        )


class ModelSettingsDialog(_ModelDialog):
    """Edit one existing model's context window, output cap and modalities."""

    def __init__(self, parent=None, model="", options=None, provider=None):
        super(ModelSettingsDialog, self).__init__(
            parent,
            "模型设置",
            "仅影响这个模型；上下文窗口、输出上限和输入类型都随模型保存。",
            model=model,
            options=options,
            provider=provider,
            allow_fetch=False,
        )


__all__ = [
    "AddModelDialog",
    "ModelCatalogFetcher",
    "ModelSettingsDialog",
]