# -*- coding: utf-8 -*-
"""Panel command handlers split out of ``AIAssistantPanel``."""
from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from .ai_panel_menus import (
    choose_attachment,
    choose_confirm_mode,
    choose_project,
)
from .ai_panel_model_menu import show_model_menu, show_thought_menu


class PanelCommandsMixin:
    """Menus and model/approval actions for the assistant panel."""

    def _show_project_menu(self):
        choose_project(self)

    def _show_confirm_menu(self):
        choose_confirm_mode(self)

    def _show_model_menu(self):
        show_model_menu(self)

    def _show_thought_menu(self):
        show_thought_menu(self)

    def _apply_approval_mode(self, mode):
        if self.presenter is not None:
            self.presenter.set_approval_mode(mode)

    def _choose_model(self, profile_id, model):
        if self.presenter is not None:
            self.presenter.activate_model(profile_id, model)

    def _choose_reasoning(self, level):
        """Cycles or picks a thinking level; the presenter owns persistence."""
        if self.presenter is not None:
            self.presenter.activate_reasoning(level)

    def _cycle_reasoning(self):
        """Ctrl+T: steps to the next level, exactly like ZCode's shortcut."""
        card = getattr(self, "card", None)
        chip = getattr(card, "btn_thought", None)
        if chip is not None and hasattr(chip, "levels"):
            if not chip.isEnabled():
                return
            levels, value = chip.levels(), chip.value()
        else:
            presenter = getattr(self, "presenter", None)
            controller = getattr(presenter, "controller", None)
            if controller is None:
                return
            levels = list(controller.thinking_levels())
            value = controller.current_reasoning()
        if len(levels) < 2:
            return
        from ..agent.reasoning import next_level

        self._choose_reasoning(next_level(value, levels))

    def _open_agent_settings(self):
        if self.presenter is not None:
            self.presenter.open_settings()

    def _on_plus_clicked(self):
        choose_attachment(self)

    def _on_mic_clicked(self):
        QMessageBox.information(
            self,
            "语音输入",
            "语音输入功能正在开发中，当前版本请使用键盘描述建模需求。",
        )
