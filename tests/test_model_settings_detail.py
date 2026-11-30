# -*- coding: utf-8 -*-
"""Provider detail edits and saving in the model settings page."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialog, QLabel  # noqa: E402

from cq_editor.agent.profiles import active_profile, find_profile  # noqa: E402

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


# ----------------------------------------------------------------------
# Detail
# ----------------------------------------------------------------------
def test_preset_endpoint_is_locked(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    assert dialog.detail.base_url.field.isReadOnly()
    assert dialog.detail.base_url_lock.isHidden() is False
    dialog._select("prov_custom")
    assert dialog.detail.base_url.field.isReadOnly() is False
    assert dialog.detail.base_url_lock.isHidden() is True
    dialog.deleteLater()


def test_api_key_eye_toggles_echo(store):
    from PySide6.QtWidgets import QLineEdit

    dialog = make_dialog(store)
    field = dialog.detail.api_key.field
    assert field.echoMode() == QLineEdit.EchoMode.Password
    dialog.detail.api_key.btn_eye.setChecked(True)
    assert field.echoMode() == QLineEdit.EchoMode.Normal
    dialog.deleteLater()


def test_base_url_edit_updates_the_profile(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    field = dialog.detail.base_url.field
    field.setText("http://10.0.0.6:9000/v1")
    field.editingFinished.emit()
    assert dialog.selected_profile().base_url == "http://10.0.0.6:9000/v1"
    assert dialog._dirty is True
    dialog.deleteLater()


def test_adding_a_model(store, monkeypatch):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")

    class _Dialog:
        def __init__(self, *_args, **_kwargs):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def model_id(self):
            return "local-14b"

    monkeypatch.setattr(
        "cq_editor.widgets.model_settings.editing.AddModelDialog", _Dialog
    )
    dialog._add_model()
    assert dialog.selected_profile().models == ["local-7b", "local-14b"]
    assert [row.model for row in dialog.detail.models.rows()] == [
        "local-7b",
        "local-14b",
    ]
    dialog.deleteLater()


def test_deleting_a_model_moves_the_active_one(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    dialog._on_model_activated("deepseek-reasoner")
    dialog._on_model_deleted("deepseek-reasoner")
    profile = dialog.selected_profile()
    assert profile.models == ["deepseek-chat"]
    assert profile.active_model == "deepseek-chat"
    dialog.deleteLater()


def test_activating_a_model_projects_the_connection(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    dialog._on_model_activated("deepseek-reasoner")
    assert dialog.config.provider.model == "deepseek-reasoner"
    assert dialog.config.active_profile == "deepseek"
    dialog.deleteLater()


def test_enabling_a_provider_updates_the_dot(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    dialog._on_enabled(False)
    assert dialog.selected_profile().enabled is False
    assert dialog.nav._items["deepseek"].dot._status == "disabled"
    dialog.deleteLater()


# ----------------------------------------------------------------------
# Providers / save
# ----------------------------------------------------------------------
def test_new_provider_is_appended_and_selected(store, monkeypatch):
    dialog = make_dialog(store)

    class _Dialog:
        def __init__(self, *_args, **_kwargs):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def values(self):
            return ("内网", "http://10.1.1.1/v1", "model-x")

    monkeypatch.setattr(
        "cq_editor.widgets.model_settings.editing.NewProviderDialog", _Dialog
    )
    dialog._new_provider()
    profile = dialog.selected_profile()
    assert profile.name == "内网"
    assert profile.models == ["model-x"]
    assert dialog.config.active_profile == profile.id
    assert dialog.nav.custom_header.isHidden() is False
    dialog.deleteLater()


def test_save_rejects_an_unconfigured_selection(store, monkeypatch):
    config = store.load()
    dialog = make_dialog(store, config)
    # Strip the selected provider so the page has nothing it can connect with.
    dialog.selected_profile().models = []
    warned = {}
    monkeypatch.setattr(
        "cq_editor.widgets.model_settings.editing.QMessageBox.warning",
        lambda *args, **kwargs: warned.setdefault("called", True),
    )
    dialog._save()
    assert warned.get("called") is True
    assert dialog.result_config is None
    dialog.deleteLater()


def test_save_returns_the_projected_config(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    dialog._on_model_activated("deepseek-reasoner")
    dialog._save()
    result = dialog.result_config
    assert result is not None
    assert result.provider.model == "deepseek-reasoner"
    assert result.provider.base_url == "https://api.deepseek.com/v1"
    assert active_profile(result).id == "deepseek"
    dialog.deleteLater()


def test_saved_config_reloads_with_the_same_selection(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    dialog._on_model_activated("deepseek-reasoner")
    dialog._save()
    assert store.save(dialog.result_config)
    reloaded = store.load()
    assert reloaded.active_profile == "deepseek"
    assert find_profile(reloaded, "deepseek").active_model == "deepseek-reasoner"
    dialog.deleteLater()


def test_dialog_reports_its_config_path(store):
    dialog = make_dialog(store)
    texts = [label.text() for label in dialog.findChildren(QLabel)]
    assert any(str(store.path) in text for text in texts)
    dialog.deleteLater()


def test_switching_provider_commits_pending_edits(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    field = dialog.detail.base_url.field
    field.setText("http://10.0.0.7:9100/v1")
    # A nav click does not blur the field, so the page must commit on switch.
    dialog._select("deepseek")
    assert find_profile(dialog.config, "prov_custom").base_url == "http://10.0.0.7:9100/v1"
    dialog.deleteLater()


# ----------------------------------------------------------------------
# Thinking levels
# ----------------------------------------------------------------------
def test_detail_shows_the_profile_levels(store):
    dialog = make_dialog(store)
    dialog._select("deepseek")
    assert [chip.value for chip in dialog.detail.reasoning._chips] == [
        "off",
        "low",
        "medium",
        "high",
        "max",
    ]
    dialog.deleteLater()


def test_editing_levels_updates_the_catalogue(store):
    dialog = make_dialog(store)
    dialog._select("deepseek")
    profile = dialog.selected_profile()
    profile.set_reasoning(profile.current_model, "high")
    dialog.detail.reasoning._delete(1)  # removes "low"
    assert "low" not in profile.reasoning_levels
    assert profile.reasoning_by_model[profile.current_model] == "high"
    dialog.detail.reasoning._delete(0)  # removes "off"
    assert profile.reasoning_levels == ["medium", "high", "max"]
    dialog.deleteLater()


def test_removing_a_level_drops_stale_model_choices(store):
    dialog = make_dialog(store)
    dialog._select("deepseek")
    profile = dialog.selected_profile()
    profile.reasoning_levels = ["off", "low", "high"]
    profile.set_reasoning(profile.current_model, "low")
    dialog._on_reasoning_levels(["off", "high"])
    assert profile.reasoning_by_model == {}
    dialog.deleteLater()
