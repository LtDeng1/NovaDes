# -*- coding: utf-8 -*-
"""Per-model context/output/input options and their projection."""
from __future__ import annotations

import json

from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.context_budget import effective_budget_chars
from cq_editor.agent.contracts import (
    AgentConfig,
    DEFAULT_CONTEXT_WINDOW,
    DEFAULT_MAX_TOKENS,
    ProviderConfig,
)
from cq_editor.agent.model_options import (
    INPUT_IMAGE,
    INPUT_TEXT,
    ModelOptions,
    normalize_input_types,
)
from cq_editor.agent.profiles import (
    ProviderProfile,
    activate_model,
    apply_active,
    find_profile,
    seed_profiles,
)

_ENV_KEYS = (
    "NOVADES_AGENT_BASE_URL",
    "NOVADES_AGENT_MODEL",
    "NOVADES_AGENT_API_KEY",
    "OPENAI_API_KEY",
)


def _clear_env(monkeypatch):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_input_types_and_limits_are_normalized():
    assert normalize_input_types(["image", "text", "image"]) == [
        INPUT_TEXT,
        INPUT_IMAGE,
    ]
    assert normalize_input_types(["vision"]) == [INPUT_IMAGE]
    assert normalize_input_types([]) == [INPUT_TEXT]

    options = ModelOptions(
        context_window=1000,
        max_tokens=0,
        input_types=["image", "unknown"],
    )
    assert options.context_window == 2_000
    assert options.max_tokens == 1
    assert options.input_types == [INPUT_IMAGE]
    assert options.supports_vision is True


def test_models_without_options_use_the_new_defaults():
    profile = ProviderProfile(
        id="p",
        name="P",
        models=["m"],
        max_tokens=6656,
        supports_vision=True,
    )
    options = profile.options_for("m")
    assert options.max_tokens == DEFAULT_MAX_TOKENS
    assert options.context_window == DEFAULT_CONTEXT_WINDOW
    assert options.input_types == [INPUT_TEXT]

    profile.set_options(
        "m",
        ModelOptions(
            context_window=128000,
            max_tokens=8192,
            input_types=[INPUT_TEXT],
        ),
    )
    assert profile.max_tokens_for("m") == 8192
    assert profile.context_window_for("m") == 128000
    assert profile.input_types_for("m") == [INPUT_TEXT]

    profile.drop_options("m")
    assert profile.options_for("m") == ModelOptions()


def test_model_options_round_trip_through_profile_and_config(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    store = AgentConfigStore(tmp_path / "config.json")
    config = AgentConfig(
        provider=ProviderConfig(base_url="http://a/v1", model="m")
    )
    seed_profiles(config)
    profile = config.profiles[0]
    profile.models = ["m"]
    profile.active_model = "m"
    profile.set_options(
        "m",
        ModelOptions(
            context_window=128000,
            max_tokens=8192,
            input_types=[INPUT_TEXT, INPUT_IMAGE],
        ),
    )
    config.active_profile = profile.id
    assert store.save(config)

    data = json.loads(store.path.read_text(encoding="utf-8"))
    saved = next(item for item in data["profiles"] if item["id"] == profile.id)
    assert saved["model_options"]["m"]["context_window"] == 128000

    loaded = store.load()
    clone = find_profile(loaded, profile.id)
    assert clone.options_for("m").max_tokens == 8192
    assert clone.options_for("m").context_window == 128000
    assert loaded.provider.max_tokens == 8192
    assert loaded.provider.context_window_tokens == 128000
    assert loaded.provider.supports_vision is True


def test_apply_active_projects_the_active_models_options():
    config = AgentConfig()
    seed_profiles(config)
    profile = find_profile(config, "deepseek")
    profile.models = ["text-only", "vision-model"]
    profile.active_model = "text-only"
    profile.set_options(
        "text-only",
        ModelOptions(context_window=32000, max_tokens=4096, input_types=[INPUT_TEXT]),
    )
    profile.set_options(
        "vision-model",
        ModelOptions(
            context_window=128000,
            max_tokens=8192,
            input_types=[INPUT_TEXT, INPUT_IMAGE],
        ),
    )
    assert activate_model(config, "deepseek", "text-only")
    assert config.provider.max_tokens == 4096
    assert config.provider.context_window_tokens == 32000
    assert config.provider.supports_vision is False

    assert activate_model(config, "deepseek", "vision-model")
    assert config.provider.max_tokens == 8192
    assert config.provider.context_window_tokens == 128000
    assert config.provider.supports_vision is True


def test_legacy_profile_without_model_options_projects_new_defaults():
    config = AgentConfig()
    seed_profiles(config)
    profile = find_profile(config, "zhipu")
    profile.max_tokens = 6656
    profile.supports_vision = True
    config.active_profile = profile.id
    apply_active(config)
    assert config.provider.max_tokens == DEFAULT_MAX_TOKENS
    assert config.provider.context_window_tokens == DEFAULT_CONTEXT_WINDOW
    assert config.provider.supports_vision is False


def test_context_window_is_capped_by_the_character_budget():
    # The model window is an upper bound; the configured working set wins.
    assert effective_budget_chars(120_000, 128_000) == 120_000
    assert effective_budget_chars(90_000, 0) == 90_000
    assert effective_budget_chars(1, 0) == 8_000
    assert effective_budget_chars(1, 2_000) == 8_000
    # The 500k fallback window must not turn 120k characters into 2M.
    assert effective_budget_chars(1, DEFAULT_CONTEXT_WINDOW) == 8_000
    assert effective_budget_chars(120_000, DEFAULT_CONTEXT_WINDOW) == 120_000
    # A window smaller than the working set still lowers the budget.
    assert effective_budget_chars(120_000, 20_000) == 80_000