# -*- coding: utf-8 -*-
"""ZCode-style model settings: a provider rail beside a provider detail pane.

ZCode's ``ModelProviderSection`` is one rounded card split into a 224px
navigation column and a detail column.  The rail groups 预置供应商 above
自定义供应商 and marks each provider with a status dot; the detail pane holds the
provider header (logo, name, enable switch, ⋯), Base URL, API format, API key
and the model list.

NovaDes keeps that layout and its ownership rule: the page edits a *catalogue*
of endpoints, and saving projects the selected profile into the single
connection the agent loop reads (see ``agent/profiles.py``).  The edits
themselves live in :mod:`editing`.
"""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)
import qtawesome as qta

from ...agent.config import AgentConfigStore
from ...agent.contracts import AgentConfig
from ...agent.profiles import find_profile, seed_profiles
from ...theme import current_theme, tokens_for
from .detail import ProviderDetail
from .editing import ProfileEditingMixin
from .nav import ProviderNavRail


class AgentSettingsDialog(ProfileEditingMixin, QDialog):
    """The model settings page; edits a copy and applies it on accept."""

    def __init__(
        self,
        parent,
        config: AgentConfig,
        store: AgentConfigStore | None = None,
        preset_key: str | None = None,
    ):
        super(AgentSettingsDialog, self).__init__(parent)
        self.setObjectName("model_settings_dialog")
        self.setWindowTitle("模型设置")
        self.setModal(True)
        self.resize(880, 620)
        self.setMinimumSize(760, 540)

        self._store = store or AgentConfigStore()
        self._original = copy.deepcopy(config)
        self._config = copy.deepcopy(config)
        # A config that predates the catalogue gets one before the page opens,
        # so the rail is never empty and the legacy endpoint stays selected.
        seed_profiles(self._config)
        self._result: AgentConfig | None = None
        self._theme = current_theme()
        self._tester = None
        self._dirty = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 14)
        outer.setSpacing(12)

        outer.addLayout(self._build_header())
        outer.addWidget(self._build_split(), 1)
        outer.addLayout(self._build_footer())

        self._select(preset_key or self._config.active_profile)
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_header(self):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.description = QLabel(
            "管理模型供应商与可用模型。列表中的模型可随时在对话面板底部切换。",
            self,
        )
        self.description.setObjectName("model_page_desc")
        self.description.setWordWrap(True)
        row.addWidget(self.description, 1)

        self.btn_refresh = QPushButton("刷新", self)
        self.btn_refresh.setObjectName("model_secondary_button")
        self.btn_refresh.setFixedHeight(28)
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setToolTip("从磁盘重新读取供应商配置")
        self.btn_refresh.clicked.connect(self._refresh)
        row.addWidget(self.btn_refresh)

        self.btn_new = QPushButton("新建供应商", self)
        self.btn_new.setObjectName("model_secondary_button")
        self.btn_new.setFixedHeight(28)
        self.btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new.clicked.connect(self._new_provider)
        row.addWidget(self.btn_new)
        return row

    def _build_split(self):
        card = QFrame(self)
        card.setObjectName("model_settings_card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setMinimumHeight(440)
        row = QHBoxLayout(card)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self.nav = ProviderNavRail(card)
        self.nav.profileSelected.connect(self._select)
        self.nav.reorderRequested.connect(self._reorder)
        row.addWidget(self.nav)

        divider = QFrame(card)
        divider.setObjectName("model_settings_divider")
        divider.setFixedWidth(1)
        row.addWidget(divider)

        # The detail column scrolls: a provider with many models plus the
        # thinking-level chips is taller than the card, and ZCode's pane
        # scrolls instead of squeezing rows into overlapping bands.
        self.detail_scroll = QScrollArea(card)
        self.detail_scroll.setObjectName("model_detail_scroll")
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.detail = ProviderDetail(self.detail_scroll)
        self.detail_scroll.setWidget(self.detail)
        self.detail.baseUrlCommitted.connect(self._on_base_url)
        self.detail.apiKeyCommitted.connect(self._on_api_key)
        self.detail.modelActivated.connect(self._on_model_activated)
        self.detail.modelDeleted.connect(self._on_model_deleted)
        self.detail.modelEditRequested.connect(self._edit_model)
        self.detail.modelAddRequested.connect(self._add_model)
        self.detail.renamed.connect(self._on_renamed)
        self.detail.deleteRequested.connect(self._delete_provider)
        self.detail.enabledChanged.connect(self._on_enabled)
        self.detail.testRequested.connect(self._test_connection)
        self.detail.reasoningLevelsChanged.connect(self._on_reasoning_levels)
        row.addWidget(self.detail_scroll, 1)

        self._sync_nav()
        return card

    def _build_footer(self):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        path = QLabel("配置文件：{}".format(self._store.path), self)
        path.setObjectName("model_page_hint")
        row.addWidget(path, 1)
        self.btn_cancel = QPushButton("取消", self)
        self.btn_cancel.setObjectName("model_secondary_button")
        self.btn_cancel.setFixedHeight(30)
        self.btn_cancel.clicked.connect(self.reject)
        row.addWidget(self.btn_cancel)
        self.btn_save = QPushButton("保存", self)
        self.btn_save.setObjectName("model_primary_button")
        self.btn_save.setFixedHeight(30)
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save)
        row.addWidget(self.btn_save)
        return row

    # ------------------------------------------------------------------
    # Selection / projection
    # ------------------------------------------------------------------
    @property
    def config(self) -> AgentConfig:
        return self._config

    @property
    def result_config(self) -> AgentConfig | None:
        return self._result

    def selected_profile_id(self) -> str:
        return self.nav.selected_id()

    def selected_profile(self):
        return find_profile(self._config, self.nav.selected_id())

    def _select(self, profile_id: str) -> None:
        if not profile_id or find_profile(self._config, profile_id) is None:
            profiles = self._config.profiles
            profile_id = profiles[0].id if profiles else ""
        # Switching away must not discard what the fields still hold.
        if profile_id != self.nav.selected_id():
            self.detail.commit_pending()
        self.nav.set_profiles(self._config.profiles, profile_id)
        self.detail.set_profile(find_profile(self._config, profile_id))
        self._sync_nav()

    def _sync_nav(self) -> None:
        self.nav.set_profiles(self._config.profiles, self.nav.selected_id())

    # ------------------------------------------------------------------
    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.nav.apply_theme(theme_name)
        self.detail.apply_theme(theme_name)
        self.btn_refresh.setIcon(qta.icon("fa5s.sync", color=tokens["text_secondary"]))
        self.btn_new.setIcon(qta.icon("fa5s.plus", color=tokens["text_secondary"]))
        self.btn_save.setIcon(qta.icon("fa5s.save", color=tokens["on_accent"]))
        self.btn_cancel.setIcon(qta.icon("fa5s.times", color=tokens["text_secondary"]))


__all__ = ["AgentSettingsDialog"]
