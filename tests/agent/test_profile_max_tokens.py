# -*- coding: utf-8 -*-
"""Legacy profile output-token caps and per-model projection."""
from __future__ import annotations

import json

from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.contracts import (
    AgentConfig,
    DEFAULT_CONTEXT_WINDOW,
    DEFAULT_MAX_TOKENS,
    MAX_MAX_TOKENS,
    ProviderConfig,
    normalize_max_tokens,
)
from cq_editor.agent.model_options import ModelOptions
from cq_editor.agent.profiles import (
    ProviderProfile,
    activate_model,
    apply_active,
    find_profile,
    profile_from_provider,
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


def test_normalize_max_tokens_clamps_and_falls_back():
    assert normalize_max_tokens(8192) == 8192
    assert normalize_max_tokens(0) == 1
    assert normalize_max_tokens(MAX_MAX_TOKENS + 1) == MAX_MAX_TOKENS
    assert normalize_max_tokens("bad") == DEFAULT_MAX_TOKENS
    assert normalize_max_tokens(None, 6656) == 6656
    assert ProviderConfig(max_tokens=0).max_tokens == 1


def test_profile_round_trips_its_output_cap():
    profile = ProviderProfile(id="p", name="P", models=["m"], max_tokens=12288)
    clone = ProviderProfile.from_dict(profile.to_dict())
    assert clone.max_tokens == 12288


def test_legacy_provider_cap_is_copied_into_the_migrated_profile():
    provider = ProviderConfig(
        base_url="http://10.0.0.2/v1", model="m", max_tokens=6656
    )
    profile = profile_from_provider(provider)
    assert profile.max_tokens == 6656


def test_apply_active_projects_the_active_models_cap():
    config = AgentConfig()
    seed_profiles(config)
    profile = find_profile(config, "deepseek")
    profile.set_options(
        profile.current_model, ModelOptions(max_tokens=16384)
    )
    assert activate_model(config, "deepseek", profile.current_model)
    assert config.provider.max_tokens == 16384


def test_old_profile_cap_is_parsed_but_model_default_wins(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "provider": {
                    "base_url": "http://10.0.0.2/v1",
                    "model": "m",
                    "max_tokens": 6656,
                },
                "profiles": [
                    {
                        "id": "prov_old",
                        "name": "旧配置",
                        "base_url": "http://10.0.0.2/v1",
                        "models": ["m"],
                        "active_model": "m",
                    }
                ],
                "active_profile": "prov_old",
            }
        ),
        encoding="utf-8",
    )
    config = AgentConfigStore(path).load()
    profile = find_profile(config, "prov_old")
    assert profile.max_tokens == 6656
    apply_active(config)
    assert config.provider.max_tokens == DEFAULT_MAX_TOKENS
    assert config.provider.context_window_tokens == DEFAULT_CONTEXT_WINDOW


def test_saved_profiles_keep_independent_caps(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    store = AgentConfigStore(tmp_path / "config.json")
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://a/v1", model="a-model", max_tokens=8192
        )
    )
    seed_profiles(config)
    first = config.profiles[0]
    first.max_tokens = 12288
    config.profiles.append(
        ProviderProfile(
            id="prov_b",
            name="B",
            base_url="http://b/v1",
            models=["b-model"],
            active_model="b-model",
            max_tokens=2048,
            model_options={"b-model": ModelOptions(max_tokens=2048)},
        )
    )
    config.active_profile = "prov_b"
    assert store.save(config)
    loaded = store.load()
    assert find_profile(loaded, first.id).max_tokens == 12288
    assert find_profile(loaded, "prov_b").max_tokens == 2048
    assert loaded.provider.max_tokens == 2048