# -*- coding: utf-8 -*-
"""Smoke tests for the ZCode-style workspace header and settings dialog."""

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

from pyqtgraph.parametertree import Parameter  # noqa: E402

from cq_editor.preferences import PreferencesTreeItem, PreferencesWidget  # noqa: E402
from cq_editor.settings import SettingsDialog  # noqa: E402
from cq_editor.settings.controls import ToggleSwitch  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def _viewer_preferences():
    return Parameter.create(
        name="Pref",
        title="3D 视口设置",
        children=[
            {"name": "auto", "title": "自动适应视图", "type": "bool", "value": True},
            {
                "name": "projection",
                "title": "相机投影类型",
                "type": "list",
                "value": "Orthographic",
                "values": ["Orthographic", "Perspective"],
            },
            {"name": "Font size", "title": "字体大小", "type": "int", "value": 12},
            {"name": "Transparency level", "title": "透明度级别", "type": "float", "value": 0.7},
        ],
    )


def _fake_window():
    window = QMainWindow()
    window.preferences = Parameter.create(
        name="Preferences",
        title="常规设置",
        children=[
            {
                "name": "Light/Dark Theme",
                "title": "界面明暗主题",
                "type": "list",
                "value": "Dark",
                "values": ["Dark", "Light"],
            }
        ],
    )
    viewer = SimpleNamespace(name="3D 视口", preferences=_viewer_preferences())
    window.components = {"viewer": viewer}
    window.area_bottom_right = None
    return window


def test_sections_and_search(_qapp):
    window = _fake_window()
    dialog = SettingsDialog(window)
    assert list(dialog.pages) == ["general", "viewer", "agent"]
    assert dialog.current_section_key == "general"
    assert dialog.crumb_current.text() == "常规"

    dialog.nav.set_query("字体")
    assert dialog.current_section_key == "viewer"
    assert dialog.nav._rows["viewer"].isHidden() is False
    assert dialog.nav._rows["general"].isHidden() is True

    dialog.nav.set_query("")
    assert dialog.nav._rows["general"].isHidden() is False
    assert dialog.nav._rows["agent"].isHidden() is False
    dialog.deleteLater()
    window.deleteLater()


def test_parameter_rows_apply_live(_qapp):
    window = _fake_window()
    dialog = SettingsDialog(window)
    page = dialog.pages["viewer"]
    preferences = window.components["viewer"].preferences

    toggle = page.rows[0].control
    assert isinstance(toggle, ToggleSwitch)
    assert toggle.isChecked() is True
    toggle.click()
    assert preferences["auto"] is False
    preferences["auto"] = True
    assert toggle.isChecked() is True

    combo = page.rows[1].control
    combo.setCurrentIndex(combo.findData("Perspective"))
    assert preferences["projection"] == "Perspective"
    preferences["projection"] = "Orthographic"
    assert combo.currentData() == "Orthographic"

    spin = page.rows[2].control
    assert spin.value() == 12
    spin.setValue(15)
    assert preferences["Font size"] == 15
    dialog.deleteLater()
    window.deleteLater()


def test_general_theme_row_updates_parameter(_qapp):
    window = _fake_window()
    dialog = SettingsDialog(window)
    combo = dialog.pages["general"].rows[0].control
    combo.setCurrentIndex(combo.findData("Light"))
    assert window.preferences["Light/Dark Theme"] == "Light"
    dialog.deleteLater()
    window.deleteLater()


def test_agent_section_rows(_qapp):
    window = _fake_window()
    dialog = SettingsDialog(window)
    dialog.show_section("agent")
    page = dialog.pages["agent"]
    assert [row.title_label.text() for row in page.rows] == [
        "模型接口",
        "变更前确认",
        "配置文件",
    ]
    assert page.rows[0].control.isEnabled() is False
    assert page.rows[1].control.isChecked() is True
    assert page.rows[2].control.width() == 250
    assert page.rows[2].control.toolTip()
    dialog.deleteLater()
    window.deleteLater()


def test_approval_mode_updates_composer_chip(_qapp):
    from PySide6.QtWidgets import QToolButton

    from cq_editor.agent.contracts import ApprovalMode
    from cq_editor.widgets.ai_agent_presenter import AgentPresenter

    class _Controller:
        busy = False

        def set_approval_mode(self, mode):
            self.mode = mode

    class _Panel:
        def __init__(self):
            self.confirm_before_change = False
            self.btn_confirm = QToolButton()

    fake = SimpleNamespace(controller=_Controller(), panel=_Panel())
    AgentPresenter.set_approval_mode(fake, ApprovalMode.ASK)
    assert fake.panel.confirm_before_change is True
    assert "变更前确认" in fake.panel.btn_confirm.text()
    AgentPresenter.set_approval_mode(fake, ApprovalMode.AUTO)
    assert fake.panel.confirm_before_change is False
    assert "自动" in fake.panel.btn_confirm.text()


def test_preferences_compat_shim(_qapp):
    assert PreferencesWidget is SettingsDialog
    item = PreferencesTreeItem("常规设置", widget=None)
    assert item.text(0) == "常规设置"
    assert PreferencesWidget.__name__ == "SettingsDialog"
