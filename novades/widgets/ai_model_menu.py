# -*- coding: utf-8 -*-
"""The composer's model menu: providers, models and the 思考强度 slider.

ZCode's ``ComposerModelMenu`` opens from the model chip and stacks three parts
— a provider row that opens the provider list, that provider's model list, and
a discrete thinking-effort slider.  This module rebuilds the surface as a
frameless ``Qt.Popup`` frame: clicking outside closes it, and every choice is
emitted as a signal so the caller keeps owning the state.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QScrollArea,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ..agent.profiles import active_profile, preset_color, preset_icon
from ..agent.reasoning import label_for
from ..theme import tokens_for
from .ai_effort_section import EffortSection
from .ai_menu_row import MenuRow, divider, heading

WIDTH = 296
LIST_MAX = 216


class ModelMenuPopup(QFrame):
    """Provider page ↔ model page, with the effort slider under the models."""

    modelChosen = Signal(str, str)  # (profile_id, model)
    levelChanged = Signal(str)
    settingsRequested = Signal()

    def __init__(self, config, parent=None):
        super(ModelMenuPopup, self).__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("model_menu_popup")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(WIDTH)
        self._config = config
        self._theme = "Dark"
        self._browse = ""
        self._rows = []

        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 6)
        column.setSpacing(0)
        self.stack_host = QWidget(self)
        self.stack = QStackedLayout(self.stack_host)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self._build_models_page())
        self.stack.addWidget(self._build_providers_page())
        column.addWidget(self.stack_host)
        column.addWidget(divider(self))
        self.btn_settings = MenuRow("模型与 API 设置…", "fa5s.cog", self)
        self.btn_settings.clicked.connect(self._open_settings)
        column.addWidget(self.btn_settings)

        self.apply_theme(self._theme)
        self._load_provider(self._default_profile_id())

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_models_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.btn_provider = MenuRow("", "fa5s.server", page)
        self.btn_provider.clicked.connect(self._show_providers)
        layout.addWidget(self.btn_provider)
        layout.addWidget(divider(page))
        layout.addWidget(heading("模型", page))

        self.model_scroll = QScrollArea(page)
        self.model_scroll.setObjectName("model_menu_scroll")
        self.model_scroll.setWidgetResizable(True)
        self.model_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.model_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        # ``QScrollArea`` reports a fixed default hint, so the popup would cut
        # the list off; the height is set per fill from the row count instead.
        self.model_scroll.setMaximumHeight(LIST_MAX)
        self.model_host = QWidget(self.model_scroll)
        self.model_layout = QVBoxLayout(self.model_host)
        self.model_layout.setContentsMargins(0, 0, 0, 0)
        self.model_layout.setSpacing(0)
        self.model_scroll.setWidget(self.model_host)
        layout.addWidget(self.model_scroll)

        self.empty = QLabel("还没有可用模型", page)
        self.empty.setObjectName("model_menu_empty")
        layout.addWidget(self.empty)

        layout.addWidget(divider(page))
        self.effort = EffortSection(page)
        self.effort.levelChanged.connect(self._on_level)
        layout.addWidget(self.effort)
        return page

    def _build_providers_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.btn_back = MenuRow("返回模型", "fa5s.chevron-left", page)
        self.btn_back.clicked.connect(self._show_models)
        layout.addWidget(self.btn_back)
        layout.addWidget(divider(page))
        layout.addWidget(heading("供应商", page))
        self.provider_host = QWidget(page)
        self.provider_layout = QVBoxLayout(self.provider_host)
        self.provider_layout.setContentsMargins(0, 0, 0, 0)
        self.provider_layout.setSpacing(0)
        layout.addWidget(self.provider_host)
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _profiles(self):
        return list(getattr(self._config, "profiles", None) or [])

    def _profile(self, profile_id):
        for candidate in self._profiles():
            if candidate.id == profile_id:
                return candidate
        return None

    def _default_profile_id(self) -> str:
        profile = active_profile(self._config)
        if profile is not None:
            return profile.id
        for candidate in self._profiles():
            if candidate.ready:
                return candidate.id
        return ""

    def _load_provider(self, profile_id: str) -> None:
        profile = self._profile(profile_id) or active_profile(self._config)
        self._browse = profile.id if profile is not None else ""
        self._clear(self.model_layout)
        self._clear(self.provider_layout)
        self._fill_providers()
        if profile is None:
            self.btn_provider.label.setText("未配置供应商")
            self.model_scroll.hide()
            self.empty.show()
            self.effort.hide()
            return
        self.btn_provider.label.setText(profile.name)
        self.btn_provider.set_icon(preset_icon(profile), preset_color(profile))
        self._fill_models(profile)
        self.effort.set_levels(profile.reasoning_levels, profile.current_reasoning)

    def _add_row(self, layout, text, icon="", selected=False, trailing="", color=""):
        row = MenuRow(text, icon, layout.parentWidget())
        row.set_icon(icon, color)
        row.set_selected(selected)
        row.trailing.setText(trailing)
        row.apply_theme(self._theme)
        layout.addWidget(row)
        self._rows.append(row)
        return row

    def _fill_models(self, profile) -> None:
        current = profile.current_model
        models = list(profile.models) if profile.enabled else []
        for model in models:
            row = self._add_row(
                self.model_layout,
                model,
                "fa5s.microchip",
                model == current,
                "✓" if model == current else "",
            )
            row.clicked.connect(
                lambda _=False, pid=profile.id, name=model: self._choose(pid, name)
            )
        self.model_scroll.setVisible(bool(models))
        self.model_scroll.setFixedHeight(min(LIST_MAX, max(1, len(models)) * 30))
        self.empty.setVisible(not models)
        self.empty.setText(
            "供应商已停用，请在设置中启用" if not profile.enabled else "还没有可用模型"
        )

    def _fill_providers(self) -> None:
        for profile in self._profiles():
            trailing = ""
            if profile.status == "disabled":
                trailing = "已停用"
            elif not profile.ready:
                trailing = "未配置"
            row = self._add_row(
                self.provider_layout,
                profile.name,
                preset_icon(profile),
                profile.id == self._browse,
                trailing,
                preset_color(profile),
            )
            row.clicked.connect(
                lambda _=False, pid=profile.id: self._pick_provider(pid)
            )

    def _clear(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Reparent first: ``deleteLater`` runs on the next event-loop
                # turn and a stale child would keep painting over the new rows.
                widget.setParent(None)
                widget.deleteLater()
        self._rows = []

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _show_providers(self) -> None:
        self.stack.setCurrentIndex(1)

    def _show_models(self) -> None:
        self.stack.setCurrentIndex(0)

    def _pick_provider(self, profile_id: str) -> None:
        profile = self._profile(profile_id)
        self._show_models()
        if profile is None or not profile.ready:
            # Browsing an unconfigured provider still shows its (empty) list so
            # the reader can see why nothing can be picked.
            self._load_provider(profile_id)
            return
        # ZCode routes a provider pick through the one model-selection path,
        # selecting that provider's current model rather than a second state.
        self._choose(profile.id, profile.current_model)

    def _choose(self, profile_id: str, model: str) -> None:
        self.modelChosen.emit(profile_id, model)
        self.close()

    def _on_level(self, level: str) -> None:
        self.levelChanged.emit(level)

    def _open_settings(self) -> None:
        self.close()
        self.settingsRequested.emit()

    def set_level(self, value: str) -> None:
        """Reflects a level accepted elsewhere without re-emitting it."""
        self.effort.set_level(value)

    # ------------------------------------------------------------------
    # Presentation
    # ------------------------------------------------------------------
    def show_at(self, button) -> None:
        """Opens above the composer chip, clamped to the screen edges."""
        self.adjustSize()
        anchor = button.mapToGlobal(button.rect().topLeft())
        screen = button.screen().availableGeometry()
        x = min(max(screen.left() + 8, anchor.x()), screen.right() - self.width() - 8)
        y = max(screen.top() + 8, anchor.y() - self.height() - 6)
        self.move(x, y)
        self.show()

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self.effort.apply_theme(theme_name)
        for row in self._rows + [self.btn_settings, self.btn_provider, self.btn_back]:
            row.apply_theme(theme_name)


__all__ = ["LIST_MAX", "ModelMenuPopup", "WIDTH"]
