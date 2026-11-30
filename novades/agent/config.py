# -*- coding: utf-8 -*-
"""Agent configuration and OpenAI-compatible provider presets."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Iterator

from .contracts import (
    AgentConfig,
    ApprovalMode,
    DEFAULT_MAX_TOKENS,
    ProviderConfig,
    normalize_context_window,
    normalize_max_tokens,
)
from .profiles import (
    PRESETS,
    ProviderProfile,
    apply_active,
    preset_by_key,
    seed_profiles,
)
from .model_options import normalize_protocol
from .sandbox import configured_mode, normalize_mode
from .storage import default_home

LOG = logging.getLogger(__name__)

__all__ = ["AgentConfigStore", "PRESETS", "preset_by_key"]


def _as_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _use_dpapi() -> bool:
    """Windows keeps its native DPAPI path; other systems use the keyring."""
    return os.name == "nt"


def _credential_connections(
    data: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yields ``(keyring_account, connection)`` for the config's secrets."""
    yield "provider", data["provider"]
    for profile in data.get("profiles") or []:
        if not isinstance(profile, dict):
            continue
        profile_id = str(profile.get("id") or "")
        yield ("profile:" + profile_id) if profile_id else "", profile


class AgentConfigStore:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path).expanduser() if path else default_home() / "config.json"

    # ------------------------------------------------------------------
    # Load / save
    # ------------------------------------------------------------------
    def load(self) -> AgentConfig:
        payload: dict[str, Any] = {}
        if self.path.is_file():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                LOG.warning("Ignoring invalid agent config: %s", exc)
                payload = {}

        if not isinstance(payload, dict):
            payload = {}
        profiles = payload.get("profiles")
        connections = profiles if isinstance(profiles, list) else []
        for connection in [payload.get("provider"), *connections]:
            if isinstance(connection, dict):
                self._restore_secret(connection)
        config = AgentConfig(
            provider=self._provider(payload.get("provider") or {}),
            approval_mode=self._approval_mode(payload.get("approval_mode")),
            max_steps=max(1, int(payload.get("max_steps", 24))),
            max_context_chars=max(
                8_000, int(payload.get("max_context_chars", 120_000))
            ),
            context_keep_recent_tool_results=max(
                1, int(payload.get("context_keep_recent_tool_results", 2))
            ),
            provider_retries=max(0, min(5, int(payload.get("provider_retries", 2)))),
            context_overflow_retries=max(
                0, min(5, int(payload.get("context_overflow_retries", 2)))
            ),
            retry_base_delay=max(
                0.0, min(30.0, float(payload.get("retry_base_delay", 0.8)))
            ),
            max_run_seconds=max(
                0.0, float(payload.get("max_run_seconds", 1800.0))
            ),
            max_run_tokens=max(
                0, int(payload.get("max_run_tokens", 2_000_000))
            ),
            script_sandbox=configured_mode(payload.get("script_sandbox")),
        )
        config.profiles = self._profiles(
            payload.get("profiles"), config.provider.max_tokens
        )
        config.active_profile = str(payload.get("active_profile") or "")
        # Environment overrides land before the catalogue is seeded, so an
        # endpoint configured only through the environment still becomes the
        # active profile instead of leaving the page with nothing selected.
        self._apply_env(config.provider)
        seed_profiles(config)
        return config

    @staticmethod
    def _restore_secret(connection: dict[str, Any]) -> None:
        protected = connection.get("api_key_dpapi")
        if protected and _use_dpapi():
            from .windows_credentials import unprotect

            try:
                connection["api_key"] = unprotect(protected)
            except (OSError, ValueError, TypeError):
                LOG.warning(
                    "The saved API key could not be decrypted for this Windows user"
                )
        account = connection.get("api_key_keyring")
        if account:
            from .credential_store import load_secret

            secret = load_secret(str(account))
            if secret:
                connection["api_key"] = secret
            elif not connection.get("api_key"):
                LOG.warning(
                    "The saved API key could not be read from the OS credential store"
                )

    @staticmethod
    def _provider(data: dict[str, Any]) -> ProviderConfig:
        return ProviderConfig(
            base_url=str(data.get("base_url") or ""),
            api_key=str(data.get("api_key") or ""),
            model=str(data.get("model") or ""),
            temperature=float(data.get("temperature", 0.2)),
            max_tokens=normalize_max_tokens(
                data.get("max_tokens", DEFAULT_MAX_TOKENS)
            ),
            timeout=float(data.get("timeout", 180.0)),
            stream=_as_bool(data.get("stream"), True),
            extra_headers=dict(data.get("extra_headers") or {}),
            reasoning=str(data.get("reasoning") or ""),
            protocol=normalize_protocol(data.get("protocol") or ""),
            supports_vision=_as_bool(data.get("supports_vision"), False),
            context_window_tokens=normalize_context_window(
                data.get("context_window_tokens", 0)
            ),
        )

    @staticmethod
    def _approval_mode(value: Any) -> ApprovalMode:
        mode_text = os.environ.get("NOVADES_AGENT_APPROVAL_MODE", value or "ask")
        try:
            return ApprovalMode(str(mode_text).lower())
        except ValueError:
            return ApprovalMode.ASK

    @staticmethod
    def _profiles(
        value: Any, default_max_tokens: int = DEFAULT_MAX_TOKENS
    ) -> list[ProviderProfile]:
        if not isinstance(value, list):
            return []
        profiles = []
        for item in value:
            if isinstance(item, dict):
                # Older configs had a single provider-wide output cap.  It
                # is still parsed into the legacy profile field, but per-model
                # options drive the request; a model without options uses the
                # shared defaults.
                profiles.append(
                    ProviderProfile.from_dict(
                        item, default_max_tokens=default_max_tokens
                    )
                )
        return profiles

    @staticmethod
    def _apply_env(provider: ProviderConfig) -> None:
        provider.base_url = os.environ.get("NOVADES_AGENT_BASE_URL", provider.base_url)
        provider.model = os.environ.get("NOVADES_AGENT_MODEL", provider.model)
        provider.api_key = os.environ.get(
            "NOVADES_AGENT_API_KEY", provider.api_key
        ) or os.environ.get("OPENAI_API_KEY", "")
        if os.environ.get("NOVADES_AGENT_STREAM"):
            provider.stream = _as_bool(os.environ["NOVADES_AGENT_STREAM"], True)
        if os.environ.get("NOVADES_AGENT_VISION"):
            provider.supports_vision = _as_bool(
                os.environ["NOVADES_AGENT_VISION"], False
            )

    def save(self, config: AgentConfig) -> bool:
        # Saving is the moment a profile becomes the connection: the two must
        # never disagree on disk, so project the active one right before write.
        apply_active(config)
        data = {
            "version": 2,
            "provider": {
                "base_url": config.provider.base_url.strip(),
                "api_key": config.provider.api_key,
                "model": config.provider.model.strip(),
                "temperature": config.provider.temperature,
                "max_tokens": config.provider.max_tokens,
                "timeout": config.provider.timeout,
                "stream": config.provider.stream,
                "extra_headers": config.provider.extra_headers,
                "reasoning": config.provider.reasoning,
                "protocol": normalize_protocol(config.provider.protocol),
                "supports_vision": config.provider.supports_vision,
                "context_window_tokens": config.provider.context_window_tokens,
            },
            "profiles": [profile.to_dict() for profile in config.profiles],
            "active_profile": config.active_profile,
            "approval_mode": config.approval_mode.value,
            "max_steps": config.max_steps,
            "max_context_chars": config.max_context_chars,
            "context_keep_recent_tool_results": (
                config.context_keep_recent_tool_results
            ),
            "provider_retries": config.provider_retries,
            "context_overflow_retries": config.context_overflow_retries,
            "retry_base_delay": config.retry_base_delay,
            "max_run_seconds": config.max_run_seconds,
            "max_run_tokens": config.max_run_tokens,
            "script_sandbox": normalize_mode(config.script_sandbox),
        }
        try:
            if _use_dpapi():
                from .windows_credentials import protect

                for connection in [data["provider"], *data["profiles"]]:
                    secret = connection.pop("api_key", "")
                    if secret:
                        connection["api_key_dpapi"] = protect(secret)
            else:
                from .credential_store import store_secret

                for account, connection in _credential_connections(data):
                    secret = connection.pop("api_key", "")
                    if not secret:
                        continue
                    if account and store_secret(account, secret):
                        connection["api_key_keyring"] = account
                    else:
                        connection["api_key"] = secret
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".json.tmp")
            temp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temp, self.path)
            try:
                self.path.chmod(0o600)
            except OSError:
                pass
            return True
        except OSError as exc:
            LOG.warning("Failed to save agent config: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Presets
    # ------------------------------------------------------------------
    @staticmethod
    def apply_preset(config: AgentConfig, key: str) -> bool:
        preset = preset_by_key(key)
        if preset is None:
            return False
        if preset.get("base_url"):
            config.provider.base_url = preset["base_url"]
        if preset.get("model"):
            config.provider.model = preset["model"]
        return True
