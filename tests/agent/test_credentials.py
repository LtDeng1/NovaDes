# -*- coding: utf-8 -*-
"""Non-Windows credential storage: OS keyring with a file fallback."""
from __future__ import annotations

import json

import pytest

from cq_editor.agent import config as config_module
from cq_editor.agent import credential_store
from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.contracts import AgentConfig, ProviderConfig
from cq_editor.agent.profiles import ProviderProfile


class FakeKeyring:
    """Small keyring stand-in: stores secrets in memory and can fail on cue."""

    def __init__(self):
        self.values: dict[tuple[str, str], str] = {}
        self.fail = False

    def get_keyring(self):
        return self

    def set_password(self, service, account, secret):
        if self.fail:
            raise RuntimeError("keychain locked")
        self.values[(service, account)] = secret

    def get_password(self, service, account):
        if self.fail:
            raise RuntimeError("keychain locked")
        return self.values.get((service, account))

    def delete_password(self, service, account):
        self.values.pop((service, account), None)


class FailBackend:
    pass


class FakeModule:
    def __init__(self, backend):
        self.backend = backend

    def get_keyring(self):
        return self.backend


@pytest.fixture
def fake_keyring(monkeypatch):
    backend = FakeKeyring()
    monkeypatch.setattr(credential_store, "_keyring", lambda: backend)
    monkeypatch.setattr(config_module, "_use_dpapi", lambda: False)
    monkeypatch.delenv("NOVADES_AGENT_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return backend


def _config():
    return AgentConfig(
        provider=ProviderConfig(
            base_url="https://api.example.test/v1",
            api_key="sk-test",
            model="test-model",
        )
    )


def _payload(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_keyring_round_trip_keeps_the_secret_out_of_json(tmp_path, fake_keyring):
    path = tmp_path / "config.json"
    store = AgentConfigStore(path)
    assert store.save(_config())

    provider = _payload(path)["provider"]
    assert "api_key" not in provider
    assert provider["api_key_keyring"] == "provider"
    assert fake_keyring.values[(credential_store.SERVICE, "provider")] == "sk-test"

    assert store.load().provider.api_key == "sk-test"


def test_profile_secret_uses_a_stable_account(tmp_path, fake_keyring):
    path = tmp_path / "config.json"
    config = _config()
    config.profiles = [
        ProviderProfile(
            id="prov-1",
            name="One",
            base_url="https://api.example.test/v1",
            api_key="sk-profile",
            models=["test-model"],
            active_model="test-model",
        )
    ]
    config.active_profile = "prov-1"
    store = AgentConfigStore(path)
    assert store.save(config)

    saved = _payload(path)["profiles"][0]
    assert "api_key" not in saved
    assert saved["api_key_keyring"] == "profile:prov-1"
    assert (
        fake_keyring.values[(credential_store.SERVICE, "profile:prov-1")]
        == "sk-profile"
    )

    loaded = store.load()
    assert loaded.profiles[0].api_key == "sk-profile"


def test_keyring_failure_falls_back_to_plaintext(tmp_path, fake_keyring):
    fake_keyring.fail = True
    path = tmp_path / "config.json"
    store = AgentConfigStore(path)
    assert store.save(_config())

    provider = _payload(path)["provider"]
    assert provider["api_key"] == "sk-test"
    assert "api_key_keyring" not in provider
    assert store.load().provider.api_key == "sk-test"


def test_missing_keyring_secret_does_not_invent_a_key(tmp_path, fake_keyring):
    path = tmp_path / "config.json"
    store = AgentConfigStore(path)
    assert store.save(_config())
    fake_keyring.values.clear()

    assert store.load().provider.api_key == ""


def test_plaintext_config_migrates_on_the_next_save(tmp_path, fake_keyring):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "provider": {
                    "base_url": "https://api.example.test/v1",
                    "api_key": "sk-old",
                    "model": "test-model",
                },
            }
        ),
        encoding="utf-8",
    )
    store = AgentConfigStore(path)
    loaded = store.load()
    assert loaded.provider.api_key == "sk-old"

    assert store.save(loaded)
    provider = _payload(path)["provider"]
    assert "api_key" not in provider
    assert provider["api_key_keyring"] == "provider"
    assert fake_keyring.values[(credential_store.SERVICE, "provider")] == "sk-old"


def test_available_rejects_fail_and_null_backends(monkeypatch):
    monkeypatch.setattr(
        credential_store, "_keyring", lambda: FakeModule(FailBackend())
    )
    assert credential_store.available() is False
    monkeypatch.setattr(
        credential_store, "_keyring", lambda: FakeModule(FakeKeyring())
    )
    assert credential_store.available() is True


def test_store_requires_an_account_and_secret(fake_keyring):
    assert credential_store.store_secret("", "secret") is False
    assert credential_store.store_secret("provider", "") is False
    assert credential_store.load_secret("") == ""


def test_delete_secret_removes_the_entry(fake_keyring):
    key = (credential_store.SERVICE, "provider")
    fake_keyring.values[key] = "sk-test"
    credential_store.delete_secret("provider")
    assert key not in fake_keyring.values
    credential_store.delete_secret("")  # no-op, must not raise