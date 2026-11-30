# -*- coding: utf-8 -*-
"""Shared setup for the model settings page tests."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.agent.config import AgentConfigStore  # noqa: E402
from cq_editor.agent.profiles import ProviderProfile, seed_profiles  # noqa: E402
from cq_editor.widgets.ai_agent_settings import AgentSettingsDialog  # noqa: E402

_APP = None


def ensure_app():
    """One QApplication for the whole test session."""
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def make_store(tmp_path):
    return AgentConfigStore(tmp_path / "config.json")


def make_dialog(store, config=None):
    config = config if config is not None else store.load()
    return AgentSettingsDialog(None, config, store)


def with_custom(config):
    """A catalogue with a keyed preset and one custom provider."""
    seed_profiles(config)
    config.profiles[1].api_key = "sk-deepseek"
    config.profiles[1].models = ["deepseek-chat", "deepseek-reasoner"]
    config.profiles.append(
        ProviderProfile(
            id="prov_custom",
            name="公司内网模型",
            base_url="http://10.0.0.5:8000/v1",
            api_key="sk-local",
            models=["local-7b"],
            active_model="local-7b",
        )
    )
    return config
