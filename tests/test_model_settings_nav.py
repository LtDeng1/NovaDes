# -*- coding: utf-8 -*-
"""Provider rail behaviour in the model settings page."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from cq_editor.agent.profiles import ProviderProfile, seed_profiles  # noqa: E402

from model_settings_fakes import (  # noqa: E402
    ensure_app,
    make_dialog,
    make_store,
    with_custom,
)


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield ensure_app()


@pytest.fixture()
def store(tmp_path):
    return make_store(tmp_path)


def test_rail_lists_presets_and_custom_group(store):
    dialog = make_dialog(store, with_custom(store.load()))
    items = dialog.nav.items()
    assert [item.label.full_text() for item in items][:5] == [
        "智谱 GLM",
        "DeepSeek",
        "通义千问 Qwen",
        "本地 Ollama",
        "OpenRouter",
    ]
    assert items[-1].label.full_text() == "公司内网模型"
    assert dialog.nav.custom_header.text() == "自定义供应商"
    assert dialog.nav.preset_header.text() == "预置供应商"
    dialog.deleteLater()


def test_rail_hides_the_custom_group_when_empty(store):
    dialog = make_dialog(store)
    assert dialog.nav.custom_header.isHidden()
    assert dialog.nav.custom_host.isHidden()
    assert dialog.nav.preset_header.isHidden() is False
    dialog.deleteLater()


def test_selecting_a_row_switches_the_detail(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    assert dialog.selected_profile_id() == "prov_custom"
    assert dialog.detail.name.full_text() == "公司内网模型"
    assert dialog.detail.base_url.field.text() == "http://10.0.0.5:8000/v1"
    assert dialog.detail.models.models() == ["local-7b"]
    dialog.deleteLater()


def test_status_dot_follows_configuration(store):
    config = store.load()
    seed_profiles(config)
    config.profiles[0].models = []
    dialog = make_dialog(store, config)
    assert dialog.nav._items["zhipu"].dot._status == "unavailable"
    assert dialog.nav._items["deepseek"].dot._status == "ready"
    # The page edits its own copy, so status changes are driven through it.
    dialog.config.profiles[2].enabled = False
    dialog._sync_nav()
    assert dialog.nav._items["qwen"].dot._status == "disabled"
    dialog.deleteLater()


def test_custom_rows_are_reorderable_and_presets_are_not(store):
    dialog = make_dialog(store, with_custom(store.load()))
    assert dialog.nav._items["prov_custom"].property("reorderable") is True
    assert dialog.nav._items["deepseek"].property("reorderable") is False
    dialog.deleteLater()


def test_reorder_keeps_presets_in_place(store):
    config = with_custom(store.load())
    config.profiles.append(
        ProviderProfile(id="prov_b", name="B", base_url="http://b/v1", models=["b"])
    )
    dialog = make_dialog(store, config)
    dialog._reorder(["prov_b", "prov_custom"])
    ids = [profile.id for profile in dialog.config.profiles]
    assert ids[:5] == ["zhipu", "deepseek", "qwen", "ollama", "openrouter"]
    assert ids[5:] == ["prov_b", "prov_custom"]
    dialog.deleteLater()


def test_dialog_sizes_follow_zcode(store):
    dialog = make_dialog(store)
    assert dialog.nav.width() == 224
    assert dialog.minimumWidth() >= 760
    dialog.deleteLater()
