# -*- coding: utf-8 -*-
"""The 「插件 / 技能」 tabs of the plugin-and-skill page."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from cq_editor.pages import PluginMarketPage  # noqa: E402
from cq_editor.pages.skill_list_page import SkillListPage  # noqa: E402
from cq_editor.plugins import PluginStore  # noqa: E402


@pytest.fixture(scope="module")
def _qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _skill(workspace, name, text):
    folder = workspace / ".novades" / "skills"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "{}.md".format(name)).write_text(text, encoding="utf-8")


def _names(page):
    return [
        label.text()
        for label in page.findChildren(QLabel)
        if label.objectName() == "plugin_card_name"
    ]


def _page(tmp_path, workspace):
    return PluginMarketPage(
        PluginStore(tmp_path / "plugins.json"),
        workspace_provider=lambda: str(workspace),
    )


def test_plugin_tab_calls_plugins_plugins_and_has_no_empty_community_segment(
    _qapp, tmp_path
):
    page = _page(tmp_path, tmp_path)
    assert page.tab == "plugins"
    assert [button.text() for _, button in page.tab_buttons] == ["插件", "技能"]
    assert [button.text() for _, button in page.segment_buttons] == ["公开", "个人"]
    assert page.btn_sources.text() == "插件源"
    assert page.btn_add_source.text() == "添加插件源"
    assert page.btn_manage.text() == "已安装插件"
    assert page.search_edit.placeholderText() == "搜索插件…"

    page.set_segment("personal")
    assert page.empty_state.isVisibleTo(page) is True
    assert "含 plugin.json 的文件夹" in page.empty_state.message.text()


def test_skills_tab_lists_the_workspace_skills_and_hides_plugin_actions(
    _qapp, tmp_path
):
    _skill(tmp_path, "fea", "# FEA\n\n项目技能正文。")
    page = _page(tmp_path, tmp_path)
    assert page.btn_sources.isHidden() is False

    page.set_tab("skills")
    assert page.tab == "skills"
    assert page.tabs.currentWidget() is page.skill_page
    assert page.btn_sources.isHidden()
    assert page.btn_add_source.isHidden()
    assert page.btn_manage.isHidden()
    names = _names(page)
    assert "fea" in names and "gears" in names and "sph" in names
    assert names.count("fea") == 1

    page.set_tab("plugins")
    assert page.tabs.currentWidget() is page.list
    assert page.btn_sources.isHidden() is False


def test_skill_list_filters_by_scope_and_search(_qapp, tmp_path):
    _skill(tmp_path, "fea", "# FEA\n\n项目技能正文。")
    _skill(tmp_path, "gears", "# 公司齿轮\n\n覆盖内置齿轮。")
    page = SkillListPage(lambda: str(tmp_path))

    page._set_scope("project")
    assert sorted(_names(page)) == ["fea", "gears"]
    page._set_scope("builtin")
    assert "fea" not in _names(page) and "sph" in _names(page)
    page._set_scope("")

    page.search_edit.setText("fEa")
    assert _names(page) == ["fea"]
    page.search_edit.setText("不存在的技能")
    assert _names(page) == []
    assert page.empty_state.isVisibleTo(page) is True


def test_skill_list_follows_the_workspace_and_shows_its_folders(_qapp, tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    _skill(first, "fea", "# FEA\n\n一。")
    _skill(second, "drawing", "# 出图\n\n二。")
    current = [first]
    page = SkillListPage(lambda: str(current[0]))
    assert "fea" in _names(page) and "drawing" not in _names(page)

    current[0] = second
    page.reload()
    assert "drawing" in _names(page) and "fea" not in _names(page)
    texts = [label.text() for label in page.roots_panel.findChildren(QLabel)]
    assert any(str(second / ".novades" / "skills") == text for text in texts)
    assert any(str(second / ".agents" / "skills") == text for text in texts)


def test_skills_tab_refresh_rereads_the_files(_qapp, tmp_path):
    page = _page(tmp_path, tmp_path)
    page.set_tab("skills")
    assert "fea" not in _names(page)

    _skill(tmp_path, "fea", "# FEA\n\n刚写的技能。")
    messages = []
    page.statusMessage.connect(messages.append)
    page.refresh()
    assert "fea" in _names(page)
    assert messages[-1] == "技能列表已刷新。"
