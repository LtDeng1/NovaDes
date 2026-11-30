# -*- coding: utf-8 -*-
"""Provider defaults are gone; models start at 256K output / 500K window."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from cq_editor.agent.contracts import (  # noqa: E402
    DEFAULT_CONTEXT_WINDOW,
    DEFAULT_MAX_TOKENS,
)
from cq_editor.agent.model_options import (  # noqa: E402
    INPUT_TEXT,
    ModelOptions,
)
from cq_editor.widgets.model_settings.model_dialog import (  # noqa: E402
    AddModelDialog,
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


def test_provider_detail_no_longer_exposes_profile_defaults(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("deepseek")
    detail = dialog.detail
    assert not hasattr(detail, "max_tokens")
    assert not hasattr(detail, "vision")
    assert not hasattr(detail, "maxTokensChanged")
    assert not hasattr(detail, "visionChanged")
    dialog.deleteLater()


def test_add_model_starts_with_new_defaults():
    dialog = AddModelDialog(None)
    assert dialog.context_window.value() == DEFAULT_CONTEXT_WINDOW
    assert dialog.max_tokens.value() == DEFAULT_MAX_TOKENS
    assert dialog.options() == ModelOptions(
        context_window=DEFAULT_CONTEXT_WINDOW,
        max_tokens=DEFAULT_MAX_TOKENS,
        input_types=[INPUT_TEXT],
    )
    dialog.deleteLater()


def test_models_without_stored_options_project_new_defaults(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    profile = dialog.selected_profile()
    # Legacy profile-wide values are still parsed but no longer drive models.
    profile.max_tokens = 6656
    profile.supports_vision = True

    options = profile.options_for("local-7b")
    assert options.context_window == DEFAULT_CONTEXT_WINDOW
    assert options.max_tokens == DEFAULT_MAX_TOKENS
    assert options.input_types == [INPUT_TEXT]

    dialog._on_model_activated("local-7b")
    assert dialog.config.provider.context_window_tokens == DEFAULT_CONTEXT_WINDOW
    assert dialog.config.provider.max_tokens == DEFAULT_MAX_TOKENS
    assert dialog.config.provider.supports_vision is False
    dialog.deleteLater()


def test_saving_keeps_per_model_defaults(store):
    dialog = make_dialog(store, with_custom(store.load()))
    dialog._select("prov_custom")
    dialog._save()

    result = dialog.result_config
    assert result is not None
    assert result.provider.max_tokens == DEFAULT_MAX_TOKENS
    assert result.provider.context_window_tokens == DEFAULT_CONTEXT_WINDOW
    assert store.save(result)
    reloaded = store.load()
    assert reloaded.provider.max_tokens == DEFAULT_MAX_TOKENS
    assert reloaded.provider.context_window_tokens == DEFAULT_CONTEXT_WINDOW
    dialog.deleteLater()