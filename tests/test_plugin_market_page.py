# -*- coding: utf-8 -*-
"""Smoke tests for the plugin marketplace store and page."""

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.pages.plugin_cards import PluginDetail  # noqa: E402
from cq_editor.plugins import (  # noqa: E402
    FEA_SOLVER_API_VERSION,
    KIND_FEA_SOLVER,
    PluginStore,
)
from cq_editor.plugins.workspace_app import workspace_app_package  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_builtins_are_installed_and_locked(tmp_path):
    store = PluginStore(tmp_path / "plugins.json")
    builtins = [record for record in store.plugins if record.builtin]
    assert builtins
    assert all(record.installed and record.enabled and record.locked for record in builtins)
    assert store.install(builtins[0].plugin_id) is False
    assert store.uninstall(builtins[0].plugin_id) is False


def test_robot_simulation_is_optional_and_only_enabled_plugins_can_open(tmp_path):
    from cq_editor.pages import PluginMarketPage

    store = PluginStore(tmp_path / "plugins.json")
    record = store.get("bundled.robot-simulation")
    assert record is not None and not record.installed and not record.locked
    page = PluginMarketPage(store)
    page.search_edit.setText(record.name)
    assert len(page._cards) == 1
    card = page._cards[0]
    card.detailRequested.emit(record.plugin_id)
    detail = page.detail_view
    assert detail.btn_open.isHidden()
    with pytest.raises(ValueError):
        workspace_app_package(record)

    opened = []
    page.appRequested.connect(opened.append)
    page.show_list()
    page._cards[0].install_button.click()
    assert page._cards[0].record.installed
    assert hasattr(page._cards[0], "switch")
    page._cards[0].detailRequested.emit(record.plugin_id)
    assert not detail.btn_open.isHidden()
    detail.btn_open.click()
    assert opened == [record.plugin_id]
    assert (workspace_app_package(record) / "example.urdf").is_file()
    assert store.set_enabled(record.plugin_id, False)
    detail.refresh()
    assert detail.btn_open.isHidden()
    detail._open_app()
    assert len(opened) == 1
    assert not PluginStore(store.path).get(record.plugin_id).enabled
    assert store.uninstall(record.plugin_id)


def test_workspace_app_cannot_load_arbitrary_entry_points(tmp_path):
    folder = tmp_path / "app"
    folder.mkdir()
    (folder / "plugin.json").write_text(
        json.dumps({"id": "app", "kind": "workspace_app", "entry": "../outside.py"}),
        encoding="utf-8",
    )
    store = PluginStore(tmp_path / "plugins.json")
    source = store.add_source(str(folder))
    plugin_id = source.source_id + ".app"
    assert store.install(plugin_id)
    with pytest.raises(ValueError):
        workspace_app_package(store.get(plugin_id))


def test_marketplace_source_adds_plugins(tmp_path):
    market = tmp_path / "market"
    plugin_dir = market / "bolt-kit"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "id": "bolt-kit",
                "name": "螺栓零件库",
                "description": "常用螺栓与螺母生成器",
                "category": "parts",
                "version": "0.2.1",
                "tags": ["紧固件"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    store = PluginStore(tmp_path / "plugins.json")
    source = store.add_source(str(market))
    assert source is not None
    record = next(
        (item for item in store.plugins if item.name == "螺栓零件库"), None
    )
    assert record is not None
    assert record.segment() == "personal"
    assert record.installed is False

    assert store.install(record.plugin_id) is True
    assert record.installed and record.enabled
    assert store.set_enabled(record.plugin_id, False) is True
    assert record.enabled is False

    # Install state survives a reload of the same file.
    reloaded = PluginStore(tmp_path / "plugins.json")
    again = next(item for item in reloaded.plugins if item.name == "螺栓零件库")
    assert again.installed is True
    assert again.enabled is False

    assert store.remove_source(source.source_id) is True
    assert not [item for item in store.plugins if item.name == "螺栓零件库"]


def test_fea_solver_plugin_is_declarative_and_enable_gated(tmp_path):
    market = tmp_path / "market"
    plugin_dir = market / "calculix"
    plugin_dir.mkdir(parents=True)
    manifest = {
        "id": "calculix",
        "name": "CalculiX 求解器",
        "category": "analysis",
        "version": "1.0.0",
        "kind": "fea_solver",
        "api_version": 1,
        "executable": "ccx",
        "env_var": "NOVADES_CCX",
        "capabilities": ["linear_static", "c3d8"],
    }
    (plugin_dir / "plugin.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )

    store = PluginStore(tmp_path / "plugins.json")
    store.add_source(str(market))
    record = next(item for item in store.plugins if item.name == "CalculiX 求解器")
    assert record.kind == KIND_FEA_SOLVER
    assert record.api_version == FEA_SOLVER_API_VERSION
    assert record.is_fea_solver is True
    assert record.solver_compatible is True
    assert record.solver_config() == {
        "plugin_id": record.plugin_id,
        "name": "CalculiX 求解器",
        "version": "1.0.0",
        "executable": "ccx",
        "env_var": "NOVADES_CCX",
        "capabilities": ["linear_static", "c3d8"],
    }
    assert PluginDetail._solver_text(record) == "ccx · $NOVADES_CCX"
    assert store.fea_solvers() == []

    store.install(record.plugin_id)
    assert [item.plugin_id for item in store.fea_solvers()] == [
        record.plugin_id
    ]
    store.set_enabled(record.plugin_id, False)
    assert store.fea_solvers() == []
    store.set_enabled(record.plugin_id, True)

    manifest["api_version"] = 2
    (plugin_dir / "plugin.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    store.refresh()
    record = next(item for item in store.plugins if item.name == "CalculiX 求解器")
    assert record.api_version == 2
    assert record.solver_compatible is False
    assert store.fea_solvers() == []


def test_page_groups_filters_and_detail(_qapp, tmp_path):
    from cq_editor.pages import PluginMarketPage

    store = PluginStore(tmp_path / "plugins.json")
    page = PluginMarketPage(store)
    assert {card.record.plugin_id for card in page._cards} == {
        "bundled.robot-simulation",
    }
    assert page.empty_state.isVisibleTo(page) is False

    page.set_segment("personal")
    assert page._cards == []
    assert page.empty_state.isVisibleTo(page) is True

    page.set_segment("public")
    for query in ("导出", "标准件"):
        page.search_edit.setText(query)
        assert page._cards == []
    page.search_edit.clear()

    first = page._cards[0].record
    messages = []
    page.statusMessage.connect(messages.append)
    page.btn_manage.click()
    assert messages[-1] == "已安装 0 个插件，其中 0 个已启用。"
    assert store.install(first.plugin_id)
    page.btn_manage.click()
    assert messages[-1] == "已安装 1 个插件，其中 1 个已启用。"

    page.show_detail(first)
    assert page.tabs.currentWidget() is page.detail_view
    assert page.detail_view.name_label.text() == first.name
    assert page._cards[-1].isVisibleTo(page) is False
    page.show_list()
    assert page.tabs.currentWidget() is page.list
    assert page._cards[-1].isVisibleTo(page) is True
    page.deleteLater()
