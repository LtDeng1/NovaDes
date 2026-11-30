# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os

from cq_editor.agent.config import AgentConfigStore, preset_by_key
from cq_editor.agent.contracts import AgentConfig, ApprovalMode, ProviderConfig

_ENV_KEYS = (
    "NOVADES_AGENT_HOME",
    "NOVADES_AGENT_BASE_URL",
    "NOVADES_AGENT_MODEL",
    "NOVADES_AGENT_API_KEY",
    "OPENAI_API_KEY",
    "NOVADES_AGENT_STREAM",
    "NOVADES_AGENT_APPROVAL_MODE",
    "NOVADES_SCRIPT_SANDBOX",
)


def clear_env(monkeypatch):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_save_and_load_round_trip(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    path = tmp_path / "config.json"
    store = AgentConfigStore(path)
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://localhost:1234/v1",
            api_key="sk-local",
            model="local-model",
            temperature=0.4,
            max_tokens=2048,
            stream=False,
        ),
        approval_mode=ApprovalMode.AUTO,
        max_steps=12,
        max_context_chars=90_000,
        context_keep_recent_tool_results=2,
        context_overflow_retries=1,
    )
    assert store.save(config)
    if os.name == "nt":
        saved = path.read_text(encoding="utf-8")
        assert "sk-local" not in saved
        assert "api_key_dpapi" in saved
    loaded = store.load()
    assert loaded.provider.base_url == "http://localhost:1234/v1"
    assert loaded.provider.api_key == "sk-local"
    assert loaded.provider.model == "local-model"
    assert loaded.provider.temperature == 0.4
    assert loaded.provider.stream is False
    assert loaded.approval_mode == ApprovalMode.AUTO
    assert loaded.max_steps == 12
    assert loaded.max_context_chars == 90_000
    assert loaded.context_keep_recent_tool_results == 2
    assert loaded.context_overflow_retries == 1


def test_missing_config_gives_defaults(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    loaded = AgentConfigStore(tmp_path / "missing.json").load()
    assert loaded.provider.is_configured is False
    assert loaded.approval_mode == ApprovalMode.ASK
    assert loaded.max_steps == 24


def test_invalid_json_is_ignored(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    loaded = AgentConfigStore(path).load()
    assert loaded.provider.base_url == ""


def test_env_overrides(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("NOVADES_AGENT_BASE_URL", "https://env.test/v1")
    monkeypatch.setenv("NOVADES_AGENT_MODEL", "env-model")
    monkeypatch.setenv("NOVADES_AGENT_API_KEY", "env-key")
    monkeypatch.setenv("NOVADES_AGENT_APPROVAL_MODE", "auto")
    monkeypatch.setenv("NOVADES_AGENT_STREAM", "0")
    loaded = AgentConfigStore(tmp_path / "config.json").load()
    assert loaded.provider.base_url == "https://env.test/v1"
    assert loaded.provider.model == "env-model"
    assert loaded.provider.api_key == "env-key"
    assert loaded.approval_mode == ApprovalMode.AUTO
    assert loaded.provider.stream is False


def test_openai_key_fallback(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "from-openai")
    loaded = AgentConfigStore(tmp_path / "config.json").load()
    assert loaded.provider.api_key == "from-openai"


def test_script_sandbox_round_trip_and_env(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    store = AgentConfigStore(tmp_path / "config.json")
    assert store.save(AgentConfig(script_sandbox="required"))
    assert store.load().script_sandbox == "required"
    monkeypatch.setenv("NOVADES_SCRIPT_SANDBOX", "best_effort")
    assert store.load().script_sandbox == "best-effort"


def test_presets():
    preset = preset_by_key("deepseek")
    assert preset is not None
    assert preset["base_url"].startswith("https://api.deepseek.com")
    config = AgentConfig()
    assert AgentConfigStore.apply_preset(config, "ollama")
    assert "11434" in config.provider.base_url
    assert not AgentConfigStore.apply_preset(config, "nope")


def test_masked_hides_key():
    config = ProviderConfig(base_url="x", api_key="secret", model="m")
    masked = config.masked()
    assert masked["api_key"] == "***"
    assert "secret" not in json.dumps(masked)
