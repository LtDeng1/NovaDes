# -*- coding: utf-8 -*-
"""Provider catalogue: presets, migration, activation and persistence."""

from __future__ import annotations

import json

from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.contracts import AgentConfig, ProviderConfig
from cq_editor.agent.profiles import (
    ProviderProfile,
    activate_model,
    active_profile,
    apply_active,
    default_profiles,
    find_profile,
    preset_by_key,
    preset_for_url,
    profile_from_provider,
    seed_profiles,
)

_ENV_KEYS = (
    "NOVADES_AGENT_BASE_URL",
    "NOVADES_AGENT_MODEL",
    "NOVADES_AGENT_API_KEY",
    "OPENAI_API_KEY",
    "NOVADES_AGENT_STREAM",
)


def clear_env(monkeypatch):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_default_profiles_skip_the_custom_slot():
    profiles = default_profiles()
    assert [p.id for p in profiles] == [
        "zhipu",
        "deepseek",
        "qwen",
        "ollama",
        "openrouter",
    ]
    assert all(p.is_preset for p in profiles)
    # A fresh preset has an endpoint and a model but no key, so it is not ready.
    assert profiles[0].status == "ready"
    assert profiles[0].api_key == ""


def test_status_reflects_enabled_and_configuration():
    profile = ProviderProfile(id="p", name="n", base_url="http://x/v1", models=["m"])
    assert profile.status == "ready"
    profile.enabled = False
    assert profile.status == "disabled"
    profile.enabled = True
    profile.models = []
    assert profile.status == "unavailable"


def test_preset_lookup_by_url():
    assert preset_for_url("https://api.deepseek.com/v1/")["key"] == "deepseek"
    assert preset_for_url("http://elsewhere/v1") is None
    assert preset_for_url("") is None
    assert preset_by_key("nope") is None


def test_profile_from_legacy_provider_keeps_the_endpoint():
    provider = ProviderConfig(
        base_url="https://api.deepseek.com/v1", api_key="k", model="deepseek-chat"
    )
    profile = profile_from_provider(provider)
    assert profile.id == "deepseek"
    assert profile.models == ["deepseek-chat"]
    assert profile.active_model == "deepseek-chat"


def test_profile_from_unknown_endpoint_is_custom():
    provider = ProviderConfig(base_url="http://10.0.0.2/v1", model="m")
    profile = profile_from_provider(provider)
    assert profile.is_preset is False
    assert profile.name == "自定义接口"
    assert profile.id.startswith("prov_")


def test_seed_profiles_leaves_a_fresh_config_unselected():
    config = AgentConfig()
    seed_profiles(config)
    assert len(config.profiles) == 5
    assert config.active_profile == ""


def test_seed_profiles_migrates_a_configured_endpoint():
    config = AgentConfig(
        provider=ProviderConfig(base_url="https://api.deepseek.com/v1", model="m")
    )
    seed_profiles(config)
    assert config.active_profile == "deepseek"
    assert config.profiles[0].is_preset


def test_seed_profiles_is_idempotent_and_repairs_selection():
    config = AgentConfig()
    seed_profiles(config)
    config.active_profile = "missing"
    seed_profiles(config)
    assert config.active_profile == config.profiles[0].id
    assert len(config.profiles) == 5


def test_activate_model_projects_into_the_connection():
    config = AgentConfig()
    seed_profiles(config)
    config.profiles[1].api_key = "sk-1"
    config.profiles[1].models = ["deepseek-chat", "deepseek-reasoner"]
    assert activate_model(config, "deepseek", "deepseek-reasoner")
    assert config.active_profile == "deepseek"
    assert config.provider.base_url == "https://api.deepseek.com/v1"
    assert config.provider.model == "deepseek-reasoner"
    assert config.provider.api_key == "sk-1"


def test_activate_model_rejects_unknown_model():
    config = AgentConfig()
    seed_profiles(config)
    assert activate_model(config, "deepseek", "not-a-model") is False
    assert activate_model(config, "missing", "deepseek-chat") is False


def test_active_profile_falls_back_to_none():
    config = AgentConfig()
    assert active_profile(config) is None
    seed_profiles(config)
    assert active_profile(config) is None
    assert find_profile(config, "qwen").name == "通义千问 Qwen"


def test_apply_active_without_selection_changes_nothing():
    config = AgentConfig(provider=ProviderConfig(base_url="http://keep/v1", model="m"))
    apply_active(config)
    assert config.provider.base_url == "http://keep/v1"


def test_store_round_trips_profiles(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    store = AgentConfigStore(tmp_path / "config.json")
    config = store.load()
    seed_profiles(config)
    config.profiles[1].api_key = "sk-deepseek"
    config.profiles[1].models = ["deepseek-chat", "deepseek-reasoner"]
    activate_model(config, "deepseek", "deepseek-reasoner")
    config.profiles.append(
        ProviderProfile(
            id="prov_custom",
            name="内网",
            base_url="http://10.0.0.5:8000/v1",
            api_key="sk-local",
            models=["local-7b"],
            active_model="local-7b",
        )
    )
    assert store.save(config)

    loaded = store.load()
    assert loaded.active_profile == "deepseek"
    assert loaded.provider.model == "deepseek-reasoner"
    custom = find_profile(loaded, "prov_custom")
    assert custom.name == "内网"
    assert custom.models == ["local-7b"]
    assert [p.id for p in loaded.profiles][-1] == "prov_custom"


def test_store_saves_the_active_profile_as_the_connection(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    path = tmp_path / "config.json"
    store = AgentConfigStore(path)
    config = store.load()
    seed_profiles(config)
    config.profiles[2].models = ["qwen-plus"]
    activate_model(config, "qwen", "qwen-plus")
    # A stale connection field must not survive the save.
    config.provider.model = "stale-model"
    assert store.save(config)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["provider"]["model"] == "qwen-plus"
    assert data["active_profile"] == "qwen"
    assert data["version"] == 2


def test_legacy_config_file_is_migrated_on_load(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "provider": {
                    "base_url": "https://api.deepseek.com/v1",
                    "model": "deepseek-chat",
                    "api_key": "sk-old",
                },
            }
        ),
        encoding="utf-8",
    )
    config = AgentConfigStore(path).load()
    assert config.active_profile == "deepseek"
    assert find_profile(config, "deepseek").api_key == "sk-old"
    assert config.provider.api_key == "sk-old"


def test_environment_endpoint_becomes_the_active_profile(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("NOVADES_AGENT_BASE_URL", "http://10.9.9.9/v1")
    monkeypatch.setenv("NOVADES_AGENT_MODEL", "env-model")
    config = AgentConfigStore(tmp_path / "config.json").load()
    active = active_profile(config)
    assert active is not None
    assert active.base_url == "http://10.9.9.9/v1"
    assert active.active_model == "env-model"


def test_garbage_profiles_are_ignored(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"profiles": ["nope", {"name": "只有名字"}], "active_profile": "x"}),
        encoding="utf-8",
    )
    config = AgentConfigStore(path).load()
    assert len(config.profiles) == 1
    assert config.profiles[0].models == []
    assert config.profiles[0].status == "unavailable"


# ----------------------------------------------------------------------
# Thinking levels
# ----------------------------------------------------------------------
def test_profile_keeps_one_level_per_model():
    profile = ProviderProfile(id="p", name="P", models=["a", "b"])
    assert profile.current_reasoning == "off"
    profile.set_reasoning("a", "high")
    profile.set_reasoning("b", "low")
    assert profile.reasoning_by_model == {"a": "high", "b": "low"}
    profile.active_model = "b"
    assert profile.current_reasoning == "low"


def test_set_reasoning_clamps_to_the_offered_scale():
    profile = ProviderProfile(
        id="p", name="P", models=["a"], reasoning_levels=["off", "high"]
    )
    profile.set_reasoning("a", "medium")
    assert profile.current_reasoning == "off"


def test_reasoning_levels_round_trip_through_dict():
    profile = ProviderProfile(id="p", name="P", models=["a"])
    profile.reasoning_levels = ["off", "low", "max"]
    profile.set_reasoning("a", "max")
    clone = ProviderProfile.from_dict(profile.to_dict())
    assert clone.reasoning_levels == ["off", "low", "max"]
    assert clone.reasoning_by_model == {"a": "max"}


def test_apply_active_projects_the_reasoning_level():
    config = AgentConfig()
    seed_profiles(config)
    profile = find_profile(config, "zhipu")
    profile.set_reasoning(profile.current_model, "high")
    activate_model(config, "zhipu", profile.current_model)
    assert config.provider.reasoning == "high"


def test_activate_reasoning_sets_it_for_the_active_model():
    from cq_editor.agent.profiles import activate_reasoning

    config = AgentConfig()
    seed_profiles(config)
    activate_model(config, "zhipu", "glm-5.3")
    assert activate_reasoning(config, "low")
    assert config.provider.reasoning == "low"
    assert find_profile(config, "zhipu").reasoning_by_model["glm-5.3"] == "low"
