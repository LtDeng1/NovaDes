# -*- coding: utf-8 -*-
"""The composer's model popup: providers, models and the effort slider."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.agent.contracts import AgentConfig  # noqa: E402
from cq_editor.agent.profiles import (  # noqa: E402
    activate_model,
    find_profile,
    seed_profiles,
)
from cq_editor.widgets.ai_model_menu import ModelMenuPopup  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def _config():
    config = AgentConfig()
    seed_profiles(config)
    config.profiles[1].models = ["deepseek-chat", "deepseek-reasoner"]
    config.profiles[2].enabled = False
    activate_model(config, "deepseek", "deepseek-chat")
    return config


def _popup(config):
    return ModelMenuPopup(config)


def _row_texts(layout):
    return [
        layout.itemAt(index).widget().label.text()
        for index in range(layout.count())
    ]


def test_models_page_lists_the_active_provider_models():
    config = _config()
    popup = _popup(config)
    assert popup.btn_provider.label.text() == "DeepSeek"
    assert _row_texts(popup.model_layout) == ["deepseek-chat", "deepseek-reasoner"]


def test_choosing_a_model_emits_the_pair_and_closes():
    config = _config()
    popup = _popup(config)
    chosen = []
    popup.modelChosen.connect(lambda pid, model: chosen.append((pid, model)))
    popup.model_layout.itemAt(1).widget().clicked.emit()
    assert chosen == [("deepseek", "deepseek-reasoner")]


def test_provider_page_lists_every_profile_and_marks_state():
    config = _config()
    popup = _popup(config)
    popup._show_providers()
    rows = [
        popup.provider_layout.itemAt(index).widget()
        for index in range(popup.provider_layout.count())
    ]
    names = [row.label.text() for row in rows]
    assert "DeepSeek" in names and "通义千问 Qwen" in names
    qwen = next(row for row in rows if row.label.text() == "通义千问 Qwen")
    assert qwen.trailing.text() == "已停用"


def test_picking_a_ready_provider_selects_its_current_model():
    config = _config()
    popup = _popup(config)
    popup._show_providers()
    chosen = []
    popup.modelChosen.connect(lambda pid, model: chosen.append((pid, model)))
    rows = [
        popup.provider_layout.itemAt(index).widget()
        for index in range(popup.provider_layout.count())
    ]
    zhipu = next(row for row in rows if row.label.text() == "智谱 GLM")
    zhipu.clicked.emit()
    assert chosen == [("zhipu", "glm-5.3")]
    assert popup.stack.currentIndex() == 0


def test_picking_a_disabled_provider_only_browses_it():
    config = _config()
    popup = _popup(config)
    popup._show_providers()
    chosen = []
    popup.modelChosen.connect(lambda pid, model: chosen.append((pid, model)))
    rows = [
        popup.provider_layout.itemAt(index).widget()
        for index in range(popup.provider_layout.count())
    ]
    qwen = next(row for row in rows if row.label.text() == "通义千问 Qwen")
    qwen.clicked.emit()
    assert chosen == []
    assert popup.btn_provider.label.text() == "通义千问 Qwen"
    assert popup.empty.isVisibleTo(popup)


def test_effort_slider_shows_the_profile_scale_and_emits_changes():
    config = _config()
    popup = _popup(config)
    levels = []
    popup.levelChanged.connect(levels.append)
    assert popup.effort.levels() == ["off", "low", "medium", "high", "max"]
    assert popup.effort.level() == "off"
    popup.effort.slider.levelChanged.emit("high")
    assert levels == ["high"]
    assert popup.effort.value.text() == "高"


def test_single_level_hides_the_slider_but_keeps_the_heading():
    config = _config()
    find_profile(config, "deepseek").reasoning_levels = ["medium"]
    popup = _popup(config)
    assert popup.effort.isVisibleTo(popup)
    assert not popup.effort.slider.isVisibleTo(popup)
    assert popup.effort.value.text() == "中"


def test_no_levels_hides_the_whole_effort_block():
    config = _config()
    find_profile(config, "deepseek").reasoning_levels = []
    popup = _popup(config)
    assert not popup.effort.isVisibleTo(popup)


def test_settings_row_emits_its_signal():
    config = _config()
    popup = _popup(config)
    opened = []
    popup.settingsRequested.connect(lambda: opened.append(True))
    popup.btn_settings.clicked.emit()
    assert opened == [True]


def test_popup_without_any_profiles_shows_the_empty_state():
    config = AgentConfig()
    popup = _popup(config)
    assert popup.btn_provider.label.text() == "未配置供应商"
    assert popup.empty.isVisibleTo(popup)
    assert not popup.effort.isVisibleTo(popup)

# ----------------------------------------------------------------------
# Panel wiring
# ----------------------------------------------------------------------
from types import SimpleNamespace  # noqa: E402

from PySide6.QtWidgets import QWidget  # noqa: E402

from cq_editor.widgets import ai_panel_model_menu  # noqa: E402


class _Panel(QWidget):
    def __init__(self, config):
        super().__init__()
        self._theme = "Dark"
        self.btn_model = QWidget(self)
        self.btn_thought = QWidget(self)
        self.chosen = []
        self.levels = []
        self.presenter = SimpleNamespace(
            controller=SimpleNamespace(
                config=config,
                thinking_levels=lambda: list(LEVELS),
                current_reasoning=lambda: "medium",
            )
        )

    def _choose_model(self, profile_id, model):
        self.chosen.append((profile_id, model))

    def _choose_reasoning(self, level):
        self.levels.append(level)


from cq_editor.agent.reasoning import LEVELS  # noqa: E402


def test_model_button_opens_the_popup_above_the_chip():
    config = _config()
    panel = _Panel(config)
    ai_panel_model_menu.show_model_menu(panel)
    assert panel._model_menu is not None
    panel._model_menu._choose("deepseek", "deepseek-reasoner")
    assert panel.chosen == [("deepseek", "deepseek-reasoner")]


def test_model_menu_slider_routes_to_the_presenter():
    config = _config()
    panel = _Panel(config)
    ai_panel_model_menu.show_model_menu(panel)
    panel._model_menu.effort.slider.levelChanged.emit("high")
    assert panel.levels == ["high"]


def test_thought_button_opens_the_level_picker():
    config = _config()
    panel = _Panel(config)
    ai_panel_model_menu.show_thought_menu(panel)
    panel._thought_menu.effort.slider.levelChanged.emit("max")
    assert panel.levels == ["max"]


def test_thought_button_is_inert_when_a_single_level_exists():
    config = _config()
    panel = _Panel(config)
    panel.presenter.controller.thinking_levels = lambda: ["medium"]
    ai_panel_model_menu.show_thought_menu(panel)
    assert getattr(panel, "_thought_menu", None) is None
