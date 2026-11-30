# -*- coding: utf-8 -*-
"""Per-model settings dialog, catalogue checkbox and model-row editing."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialog  # noqa: E402

from cq_editor.agent.contracts import (  # noqa: E402
    DEFAULT_CONTEXT_WINDOW,
    DEFAULT_MAX_TOKENS,
    ProviderConfig,
)
from cq_editor.agent.model_catalog import RemoteModel  # noqa: E402
from cq_editor.agent.model_options import (  # noqa: E402
    INPUT_IMAGE,
    INPUT_TEXT,
    ModelOptions,
)
from cq_editor.widgets.model_settings.model_dialog import (  # noqa: E402
    AddModelDialog,
    ModelSettingsDialog,
)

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


def test_add_dialog_applies_fetched_metadata():
    dialog = AddModelDialog(
        None,
        provider=ProviderConfig(base_url="http://10.0.0.5:8000/v1"),
    )
    assert dialog.context_window.value() == DEFAULT_CONTEXT_WINDOW
    assert dialog.max_tokens.value() == DEFAULT_MAX_TOKENS
    dialog._on_fetched(
        True,
        [
            RemoteModel(
                "vision-model",
                context_window=128000,
                max_tokens=4096,
                input_types=[INPUT_TEXT, INPUT_IMAGE],
            )
        ],
        "",
    )
    assert dialog.model_id() == "vision-model"
    assert dialog.context_window.value() == 128000
    assert dialog.max_tokens.value() == 4096
    assert dialog.text_check.isChecked() is True
    assert dialog.image_check.isChecked() is True
    assert dialog.options() == ModelOptions(
        context_window=128000,
        max_tokens=4096,
        input_types=[INPUT_TEXT, INPUT_IMAGE],
    )
    dialog.deleteLater()


def test_add_dialog_rejects_duplicates_and_empty_model():
    dialog = AddModelDialog(None, existing=["already-there"])
    dialog.model_combo.setEditText("already-there")
    assert dialog.is_valid() is False
    dialog.model_combo.setEditText("")
    assert dialog.is_valid() is False
    dialog.model_combo.setEditText("new-model")
    assert dialog.is_valid() is True
    dialog.deleteLater()


def test_model_settings_dialog_edits_existing_options():
    dialog = ModelSettingsDialog(
        None,
        model="m",
        options=ModelOptions(
            context_window=32000,
            max_tokens=4096,
            input_types=[INPUT_TEXT],
        ),
    )
    assert dialog.model_id() == "m"
    assert dialog.context_window.value() == 32000
    assert dialog.max_tokens.value() == 4096
    assert dialog.image_check.isChecked() is False

    dialog.context_window.set_value(64000)
    dialog.image_check.setChecked(True)
    assert dialog.options() == ModelOptions(
        context_window=64000,
        max_tokens=4096,
        input_types=[INPUT_TEXT, INPUT_IMAGE],
    )
    dialog.deleteLater()


def test_add_model_handler_stores_its_options(store, monkeypatch):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")

    class _Dialog:
        def __init__(self, *_args, **_kwargs):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def model_id(self):
            return "local-14b"

        def options(self):
            return ModelOptions(
                context_window=64000,
                max_tokens=8192,
                input_types=[INPUT_TEXT, INPUT_IMAGE],
            )

    monkeypatch.setattr(
        "cq_editor.widgets.model_settings.editing.AddModelDialog", _Dialog
    )
    dialog._add_model()
    profile = dialog.selected_profile()
    assert profile.models == ["local-7b", "local-14b"]
    assert profile.options_for("local-14b").max_tokens == 8192
    assert profile.options_for("local-14b").context_window == 64000
    dialog.deleteLater()


def test_edit_button_updates_and_projects_the_active_model(store, monkeypatch):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    dialog._on_model_activated("local-7b")

    class _Dialog:
        def __init__(self, *_args, **_kwargs):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def options(self):
            return ModelOptions(
                context_window=128000,
                max_tokens=12288,
                input_types=[INPUT_TEXT, INPUT_IMAGE],
            )

    monkeypatch.setattr(
        "cq_editor.widgets.model_settings.editing.ModelSettingsDialog", _Dialog
    )
    row = dialog.detail.models.rows()[0]
    row.btn_edit.click()

    profile = dialog.selected_profile()
    assert profile.options_for("local-7b").context_window == 128000
    assert dialog.config.provider.context_window_tokens == 128000
    assert dialog.config.provider.max_tokens == 12288
    assert dialog.config.provider.supports_vision is True
    assert dialog._dirty is True
    dialog.deleteLater()


def test_deleting_a_model_drops_its_options(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    profile = dialog.selected_profile()
    profile.set_options(
        "local-7b", ModelOptions(max_tokens=8192, input_types=[INPUT_TEXT])
    )
    dialog._on_model_deleted("local-7b")
    assert "local-7b" not in profile.model_options
    dialog.deleteLater()