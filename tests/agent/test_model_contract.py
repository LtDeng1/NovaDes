# -*- coding: utf-8 -*-
"""Model capabilities, option validation and protocol adaptation (item 7)."""
from __future__ import annotations

import pytest

from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.contracts import AgentConfig, ProviderConfig
from cq_editor.agent.model_contract import (
    blocking_issues,
    capabilities_for,
    issues_to_dict,
    validate_model,
    validate_provider,
)
from cq_editor.agent.model_options import ModelOptions, PROTOCOL_OPENAI
from cq_editor.agent.profiles import ProviderProfile, apply_active
from cq_editor.agent.provider import ProviderError
from cq_editor.agent.providers.openai_compat import OpenAICompatibleProvider
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore

_ENV_KEYS = (
    "NOVADES_AGENT_BASE_URL",
    "NOVADES_AGENT_MODEL",
    "NOVADES_AGENT_API_KEY",
    "OPENAI_API_KEY",
    "NOVADES_AGENT_STREAM",
    "NOVADES_AGENT_APPROVAL_MODE",
)


def _clear_env(monkeypatch):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_capabilities_declare_protocol_modalities_and_levels():
    options = ModelOptions(input_types=["text", "image"], context_window=128_000)
    caps = capabilities_for(options, ["off", "high"])
    assert caps.protocol == PROTOCOL_OPENAI
    assert caps.protocol_label.startswith("OpenAI")
    assert caps.tool_calls is True
    assert caps.vision is True
    assert caps.input_types == ("text", "image")
    assert caps.reasoning_levels == ("off", "high")
    assert caps.max_context_window == 128_000
    assert caps.to_dict()["protocol"] == PROTOCOL_OPENAI


def test_unsupported_protocol_is_a_blocking_issue():
    issues = validate_model(ProviderConfig(base_url="u", model="m", protocol="anthropic"))
    assert [issue.code for issue in issues] == ["unsupported_protocol"]
    assert blocking_issues(issues)
    assert issues[0].blocks is True
    assert "OpenAI" in issues[0].message
    assert issues_to_dict(issues)[0]["severity"] == "error"


def test_missing_connection_fields_are_reported():
    issues = validate_model(ProviderConfig())
    codes = {issue.code for issue in issues}
    assert {"missing_base_url", "missing_model"} <= codes


def test_output_cap_and_window_are_cross_checked():
    too_large = ProviderConfig(
        base_url="u", model="m", context_window_tokens=4_000, max_tokens=4_000
    )
    assert "output_exceeds_window" in {
        issue.code for issue in validate_model(too_large)
    }

    tight = ProviderConfig(
        base_url="u", model="m", context_window_tokens=2_500, max_tokens=2_000
    )
    issues = validate_model(tight)
    assert [issue.code for issue in issues] == ["tight_context_room"]
    assert not blocking_issues(issues)

    undeclared = ProviderConfig(base_url="u", model="m", max_tokens=9_000)
    assert validate_provider(undeclared) == []


def test_unknown_reasoning_level_is_a_warning():
    issues = validate_model(
        ProviderConfig(base_url="u", model="m"),
        reasoning_levels=["galactic"],
    )
    assert [issue.code for issue in issues] == ["unknown_reasoning_level"]
    assert not blocking_issues(issues)


def test_adapter_rejects_unimplemented_protocol_before_any_request():
    provider = OpenAICompatibleProvider()
    config = ProviderConfig(base_url="http://x", model="m", protocol="bedrock")
    with pytest.raises(ProviderError, match="不支持的模型协议"):
        next(provider.stream([], [], config, None))


def test_runtime_reports_unsupported_protocol_as_unconfigured(tmp_path):
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://x", model="m", protocol="anthropic"
        )
    )
    runtime = AgentRuntime(
        config=config,
        session=AgentSession(),
        dispatcher=None,
        provider=object(),
        store=SessionStore(tmp_path / "store"),
    )
    assert runtime.is_configured() is False
    config.provider.protocol = PROTOCOL_OPENAI
    assert runtime.is_configured() is True


def test_protocol_and_run_budgets_round_trip(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    store = AgentConfigStore(tmp_path / "config.json")
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://localhost/v1",
            model="local",
            protocol="openai-compatible",
        ),
        max_run_seconds=90.0,
        max_run_tokens=123_456,
    )
    assert store.save(config)
    loaded = store.load()
    assert loaded.provider.protocol == PROTOCOL_OPENAI
    assert loaded.max_run_seconds == 90.0
    assert loaded.max_run_tokens == 123_456
    assert loaded.provider.masked()["protocol"] == PROTOCOL_OPENAI


def test_apply_active_projects_the_model_protocol():
    profile = ProviderProfile(
        id="p", name="p", base_url="http://x", models=["m"]
    )
    profile.set_options("m", ModelOptions(protocol="grpc"))
    config = AgentConfig(profiles=[profile], active_profile="p")
    apply_active(config)
    assert config.provider.protocol == "grpc"