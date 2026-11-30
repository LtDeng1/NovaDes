# -*- coding: utf-8 -*-
"""Composer menus: the model picker and the thinking-level picker.

Both buttons open ZCode-style popups (``ModelMenuPopup`` / ``ThoughtPopup``)
instead of a native ``QMenu``: the model picker needs a provider page, a model
list and the effort slider in one surface, which a menu cannot express.  The
module only routes signals to the presenter; it caches nothing but the live
popup, which Qt requires so the frame is not garbage collected while open.
"""
from __future__ import annotations

from .ai_model_menu import ModelMenuPopup
from .ai_thought_popup import ThoughtPopup


def _config(panel):
    presenter = getattr(panel, "presenter", None)
    controller = getattr(presenter, "controller", None)
    return getattr(controller, "config", None)


def _theme(panel):
    return getattr(panel, "_theme", "Dark")


def _keep(panel, attr, popup):
    """Holds the popup on the panel; replacing it drops the previous one."""
    previous = getattr(panel, attr, None)
    if previous is not None:
        try:
            previous.close()
            previous.deleteLater()
        except RuntimeError:
            pass
    setattr(panel, attr, popup)


def show_model_menu(panel):
    """Opens the provider/model/effort popup above the model chip."""
    config = _config(panel)
    if config is None:
        return
    popup = ModelMenuPopup(config, panel)
    popup.apply_theme(_theme(panel))
    popup.modelChosen.connect(lambda pid, model: _choose_model(panel, pid, model))
    popup.levelChanged.connect(
        lambda level: _choose_level(panel, level, popup.set_level)
    )
    popup.settingsRequested.connect(lambda: _open_settings(panel))
    _keep(panel, "_model_menu", popup)
    popup.show_at(panel.btn_model)


def show_thought_menu(panel):
    """Opens the thinking-level slider above the brain chip."""
    presenter = getattr(panel, "presenter", None)
    controller = getattr(presenter, "controller", None)
    if controller is None:
        return
    levels = list(controller.thinking_levels())
    if len(levels) < 2:
        # A single stop is a fixed setting; the chip is already inert, so there
        # is nothing to pick.
        return
    popup = ThoughtPopup(levels, controller.current_reasoning(), panel)
    popup.apply_theme(_theme(panel))
    popup.levelChanged.connect(
        lambda level: _choose_level(panel, level, popup.set_level)
    )
    _keep(panel, "_thought_menu", popup)
    anchor = getattr(panel, "btn_thought", None) or getattr(
        panel, "btn_model", None
    )
    if anchor is not None:
        popup.show_at(anchor)


def _choose_model(panel, profile_id, model):
    handler = getattr(panel, "_choose_model", None)
    if callable(handler):
        handler(profile_id, model)
        return
    panel.selected_model = model
    panel.btn_model.setText("%s ▾" % model)


def _choose_level(panel, level, rollback=None):
    """Forwards the pick; a rejected change snaps the slider back."""
    handler = getattr(panel, "_choose_reasoning", None)
    if callable(handler):
        handler(level)
    presenter = getattr(panel, "presenter", None)
    controller = getattr(presenter, "controller", None)
    if callable(rollback) and controller is not None:
        rollback(controller.current_reasoning())


def _open_settings(panel):
    handler = getattr(panel, "_open_agent_settings", None)
    if callable(handler):
        handler()


__all__ = ["show_model_menu", "show_thought_menu"]
