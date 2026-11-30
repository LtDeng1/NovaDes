# -*- coding: utf-8 -*-
"""Provider profiles: the catalogue behind the model settings page.

A profile is one endpoint the user can switch to — a preset service or a
custom OpenAI-compatible one — with its own key and model list.  The
*effective* connection stays in :class:`AgentConfig.provider`;
:func:`apply_active` copies the selected profile into it, so the agent loop
never reads the catalogue and there is still only one source of truth for the
connection it uses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .contracts import (
    DEFAULT_MAX_TOKENS,
    new_id,
    normalize_max_tokens,
)
from .model_options import (
    INPUT_IMAGE,
    ModelOptions,
    ModelOptionsMixin,
    model_options_to_dict,
    normalize_model_options_map,
)
from .provider_presets import (
    API_FORMAT_LABEL,
    PRESETS,
    normalized,
    preset_by_key,
    preset_color,
    preset_for_url,
    preset_icon,
)
from .reasoning import LEVELS, normalize


@dataclass
class ProviderProfile(ModelOptionsMixin):
    """One endpoint the user can switch to, with its own key and models."""

    id: str
    name: str
    base_url: str = ""
    api_key: str = ""
    models: list[str] = field(default_factory=list)
    active_model: str = ""
    preset: str = ""
    enabled: bool = True
    # Thinking levels this provider offers, lowest first.  ZCode keeps one
    # ordered list per model; NovaDes keeps one per provider, which is what an
    # OpenAI-compatible endpoint's ``reasoning_effort`` scale actually is.
    reasoning_levels: list[str] = field(default_factory=lambda: list(LEVELS))
    # Chosen level per model id, so switching models restores its own setting.
    reasoning_by_model: dict[str, str] = field(default_factory=dict)
    # Legacy profile-wide values: loaded from older configs but no longer
    # editable in the UI.  Per-model options are authoritative.
    supports_vision: bool = False
    max_tokens: int = DEFAULT_MAX_TOKENS
    # Per-model options, keyed by model id.  A model without an entry uses the
    # shared defaults from :class:`ModelOptions`.
    model_options: dict[str, ModelOptions] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.max_tokens = normalize_max_tokens(self.max_tokens)
        self.model_options = normalize_model_options_map(self.model_options)

    @property
    def is_preset(self) -> bool:
        return bool(self.preset)

    @property
    def current_model(self) -> str:
        if self.active_model in self.models:
            return self.active_model
        return self.models[0] if self.models else ""

    @property
    def current_reasoning(self) -> str:
        """The thinking level for the active model, clamped to the offered list."""
        levels = self.reasoning_levels or list(LEVELS)
        return normalize(self.reasoning_by_model.get(self.current_model, ""), levels)

    def set_reasoning(self, model: str, level: str) -> None:
        levels = self.reasoning_levels or list(LEVELS)
        self.reasoning_by_model[model] = normalize(level, levels)

    @property
    def ready(self) -> bool:
        """A profile can serve requests: enabled, an endpoint and a model."""
        return bool(self.enabled and normalized(self.base_url) and self.models)

    @property
    def status(self) -> str:
        """ZCode's three-state dot: disabled, unavailable, ready."""
        if not self.enabled:
            return "disabled"
        return "ready" if self.ready else "unavailable"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "base_url": self.base_url,
            "api_key": self.api_key,
            "models": list(self.models),
            "active_model": self.active_model,
            "preset": self.preset,
            "enabled": self.enabled,
            "reasoning_levels": list(self.reasoning_levels),
            "reasoning_by_model": dict(self.reasoning_by_model),
            "max_tokens": self.max_tokens,
            "supports_vision": self.supports_vision,
            "model_options": model_options_to_dict(self.model_options),
        }

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        default_max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> "ProviderProfile":
        models = data.get("models")
        if not isinstance(models, list):
            models = []
        levels = data.get("reasoning_levels")
        if not isinstance(levels, list) or not levels:
            levels = list(LEVELS)
        by_model = data.get("reasoning_by_model")
        if not isinstance(by_model, dict):
            by_model = {}
        max_tokens = normalize_max_tokens(
            data.get("max_tokens"), default_max_tokens
        )
        return cls(
            id=str(data.get("id") or new_id("prov")),
            name=str(data.get("name") or "未命名供应商"),
            base_url=str(data.get("base_url") or ""),
            api_key=str(data.get("api_key") or ""),
            models=[str(model) for model in models if str(model).strip()],
            active_model=str(data.get("active_model") or ""),
            preset=str(data.get("preset") or ""),
            enabled=bool(data.get("enabled", True)),
            reasoning_levels=[str(level) for level in levels if str(level).strip()],
            reasoning_by_model={
                str(key): str(value) for key, value in by_model.items() if value
            },
            max_tokens=max_tokens,
            supports_vision=bool(data.get("supports_vision", False)),
            model_options=normalize_model_options_map(
                data.get("model_options")
            ),
        )


def default_profiles() -> list[ProviderProfile]:
    """Every preset as an unconfigured profile, ready to receive a key.

    ``custom`` is not one of them: the settings page's 新建供应商 button owns
    user endpoints, exactly as ZCode keeps its custom group for those.
    """
    profiles: list[ProviderProfile] = []
    for preset in PRESETS:
        if preset["key"] == "custom":
            continue
        model = preset.get("model") or ""
        profiles.append(
            ProviderProfile(
                id=preset["key"],
                name=preset["label"],
                base_url=preset.get("base_url") or "",
                models=[model] if model else [],
                active_model=model,
                preset=preset["key"],
            )
        )
    return profiles


def profile_from_provider(provider) -> ProviderProfile:
    """Migrates a legacy single-endpoint config into one profile."""
    preset = preset_for_url(provider.base_url)
    model = (provider.model or "").strip()
    return ProviderProfile(
        id=preset["key"] if preset else new_id("prov"),
        name=preset["label"] if preset else "自定义接口",
        base_url=provider.base_url,
        api_key=provider.api_key,
        models=[model] if model else [],
        active_model=model,
        preset=preset["key"] if preset else "",
        max_tokens=normalize_max_tokens(
            getattr(provider, "max_tokens", DEFAULT_MAX_TOKENS)
        ),
        supports_vision=bool(getattr(provider, "supports_vision", False)),
    )


def active_profile(config) -> ProviderProfile | None:
    for profile in config.profiles:
        if profile.id == config.active_profile:
            return profile
    return None


def find_profile(config, profile_id: str) -> ProviderProfile | None:
    for profile in config.profiles:
        if profile.id == profile_id:
            return profile
    return None


def seed_profiles(config) -> None:
    """Gives a config without a catalogue one, without inventing a connection.

    A fresh install gets every preset (so the page has content) but no active
    profile: nothing is "configured" until the user picks one and saves.
    """
    if config.profiles:
        if config.active_profile and active_profile(config) is None:
            config.active_profile = config.profiles[0].id
        return
    provider = config.provider
    if normalized(provider.base_url) or (provider.model or "").strip():
        config.profiles = [profile_from_provider(provider)]
        config.active_profile = config.profiles[0].id
        return
    config.profiles = default_profiles()
    config.active_profile = ""


def apply_active(config) -> None:
    """Copies the active profile into the connection the loop reads."""
    profile = active_profile(config)
    if profile is None:
        return
    config.provider.base_url = profile.base_url
    config.provider.api_key = profile.api_key
    model = profile.current_model
    options = profile.options_for(model)
    config.provider.model = model
    config.provider.reasoning = profile.current_reasoning
    config.provider.max_tokens = normalize_max_tokens(options.max_tokens)
    config.provider.context_window_tokens = options.context_window
    config.provider.protocol = options.protocol
    config.provider.supports_vision = INPUT_IMAGE in options.input_types


def activate_model(config, profile_id: str, model: str) -> bool:
    """Switches the effective connection to one profile/model pair."""
    profile = find_profile(config, profile_id)
    if profile is None or model not in profile.models:
        return False
    config.active_profile = profile.id
    profile.active_model = model
    apply_active(config)
    return True


def activate_reasoning(config, level: str) -> bool:
    """Sets the thinking level for the active model and reprojects it."""
    profile = active_profile(config)
    if profile is None or not profile.models:
        return False
    profile.set_reasoning(profile.current_model, level)
    apply_active(config)
    return True


__all__ = [
    "API_FORMAT_LABEL",
    "PRESETS",
    "ProviderProfile",
    "activate_model",
    "activate_reasoning",
    "active_profile",
    "apply_active",
    "default_profiles",
    "find_profile",
    "preset_by_key",
    "preset_color",
    "preset_for_url",
    "preset_icon",
    "profile_from_provider",
    "seed_profiles",
]
