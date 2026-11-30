# -*- coding: utf-8 -*-
"""Edits behind the model settings page.

The dialog owns the layout and the selection; every mutation of the profile
catalogue lives here so both stay readable and the page has one write path.
Nothing here touches widgets except to re-project the state it just changed.
"""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QMessageBox

from ...agent.contracts import new_id
from ...agent.profiles import ProviderProfile, apply_active
from .connection import ConnectionEditingMixin
from .forms import AddModelDialog, ModelSettingsDialog, NewProviderDialog


class ProfileEditingMixin(ConnectionEditingMixin):
    """Catalogue mutations for :class:`AgentSettingsDialog`."""

    # ------------------------------------------------------------------
    # Detail edits
    # ------------------------------------------------------------------
    def _touch(self) -> None:
        self._dirty = True

    def _on_base_url(self, value: str) -> None:
        profile = self.selected_profile()
        if profile is None:
            return
        profile.base_url = value
        self._touch()
        self._sync_nav()
        self.detail.set_profile(profile)

    def _on_api_key(self, value: str) -> None:
        profile = self.selected_profile()
        if profile is None:
            return
        profile.api_key = value
        self._touch()
        self._sync_nav()

    def _on_model_activated(self, model: str) -> None:
        profile = self.selected_profile()
        if profile is None or model not in profile.models:
            return
        profile.active_model = model
        self._config.active_profile = profile.id
        apply_active(self._config)
        self._touch()

    def _on_model_deleted(self, model: str) -> None:
        profile = self.selected_profile()
        if profile is None or model not in profile.models:
            return
        profile.models.remove(model)
        profile.drop_options(model)
        if profile.active_model == model:
            profile.active_model = profile.models[0] if profile.models else ""
        if self._config.active_profile == profile.id:
            apply_active(self._config)
        self._touch()
        self.detail.set_profile(profile)
        self._sync_nav()

    def _add_model(self) -> None:
        profile = self.selected_profile()
        if profile is None:
            return
        # The catalogue request uses the endpoint/key currently in the pane,
        # so commit any field the user typed before opening the dialog.
        self.detail.commit_pending()
        dialog = AddModelDialog(
            self,
            profile.models,
            provider=self._provider_config(profile),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        model = dialog.model_id()
        if not model or model in profile.models:
            return
        options = getattr(dialog, "options", None)
        if callable(options):
            profile.set_options(model, options())
        profile.models.append(model)
        if not profile.active_model:
            profile.active_model = model
        if self._config.active_profile == profile.id:
            apply_active(self._config)
        self._touch()
        self.detail.set_profile(profile)
        self._sync_nav()

    def _edit_model(self, model: str) -> None:
        profile = self.selected_profile()
        if profile is None or model not in profile.models:
            return
        dialog = ModelSettingsDialog(
            self,
            model=model,
            options=profile.options_for(model),
            provider=self._provider_config(profile),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        profile.set_options(model, dialog.options())
        if (
            self._config.active_profile == profile.id
            and profile.current_model == model
        ):
            apply_active(self._config)
        self._touch()
        self.detail.set_profile(profile)

    def _on_renamed(self, name: str) -> None:
        profile = self.selected_profile()
        if profile is None:
            return
        profile.name = name
        self._touch()
        self._sync_nav()
        self.detail.set_profile(profile)

    def _on_reasoning_levels(self, levels) -> None:
        """Saves the edited thinking scale, keeping each model's choice valid."""
        profile = self.selected_profile()
        if profile is None:
            return
        values = [str(level).strip() for level in levels if str(level).strip()]
        if not values:
            return
        profile.reasoning_levels = values
        # A model whose stored level vanished from the scale falls back to the
        # lowest one instead of holding a value the slider cannot show.
        profile.reasoning_by_model = {
            model: level
            for model, level in profile.reasoning_by_model.items()
            if level in values
        }
        self._touch()

    def _on_enabled(self, enabled: bool) -> None:
        profile = self.selected_profile()
        if profile is None:
            return
        profile.enabled = bool(enabled)
        self._touch()
        self._sync_nav()

    # ------------------------------------------------------------------
    # Providers
    # ------------------------------------------------------------------
    def _new_provider(self) -> None:
        dialog = NewProviderDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, url, model = dialog.values()
        if not name:
            return
        profile = ProviderProfile(
            id=new_id("prov"),
            name=name,
            base_url=url,
            models=[model] if model else [],
            active_model=model,
        )
        self._config.profiles.append(profile)
        self._config.active_profile = profile.id
        apply_active(self._config)
        self._touch()
        self._select(profile.id)

    def _delete_provider(self) -> None:
        profile = self.selected_profile()
        if profile is None or profile.is_preset:
            return
        answer = QMessageBox.question(
            self,
            "删除供应商",
            "确定删除「{}」？该供应商的 API Key 也会一并移除。".format(profile.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._config.profiles = [
            item for item in self._config.profiles if item.id != profile.id
        ]
        if self._config.active_profile == profile.id:
            self._config.active_profile = ""
        self._touch()
        self._select("")

    def _reorder(self, order) -> None:
        """Applies a custom-group drag order, leaving presets where they are."""
        custom = [p for p in self._config.profiles if not p.is_preset]
        by_id = {p.id: p for p in custom}
        reordered = [by_id[key] for key in order if key in by_id]
        if len(reordered) != len(custom):
            return
        position = 0
        for index, profile in enumerate(self._config.profiles):
            if profile.is_preset:
                continue
            self._config.profiles[index] = reordered[position]
            position += 1
        self._touch()
        self._sync_nav()

    def _refresh(self) -> None:
        if self._dirty:
            answer = QMessageBox.question(
                self,
                "刷新供应商",
                "刷新会丢弃尚未保存的修改，是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        selected = self.nav.selected_id()
        self._config = self._store.load()
        self._dirty = False
        self._select(selected)

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def _save(self) -> None:
        # The pane on screen is what the user is configuring, so saving commits
        # that provider rather than a selection left over from an earlier visit.
        self.detail.commit_pending()
        profile = self.selected_profile()
        if profile is None or not profile.ready:
            QMessageBox.warning(
                self, "模型设置不完整", "请先选择一个供应商并为其添加模型。"
            )
            return
        self._config.active_profile = profile.id
        apply_active(self._config)
        self._result = self._config
        self.accept()


__all__ = ["ProfileEditingMixin"]
