# -*- coding: utf-8 -*-
"""Endpoint presets shown in the model settings and the composer menu.

Presets are ZCode's fixed providers: a label, a sample endpoint and a brand
glyph.  The model ids are examples only — model names change often, so the
settings page always lets the user edit the list.  Nothing here holds state;
:mod:`cq_editor.agent.profiles` builds the user's catalogue from these rows.
"""
from __future__ import annotations

# NovaDes implements one wire format; ZCode shows the same field read-only for
# endpoints it cannot renegotiate, so the settings page mirrors that.
API_FORMAT_LABEL = "OpenAI Chat Completions (/chat/completions)"

# Base URLs are examples.  Model ids change frequently, so the settings page
# always lets the user edit the model list.
PRESETS: tuple[dict[str, str], ...] = (
    {
        "key": "zhipu",
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-5.3",
        "icon": "fa5s.brain",
        "color": "#4a90e2",
    },
    {
        "key": "deepseek",
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "icon": "fa5s.wave-square",
        "color": "#4d6bfe",
    },
    {
        "key": "qwen",
        "label": "通义千问 Qwen",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "icon": "fa5s.cloud",
        "color": "#615ced",
    },
    {
        "key": "ollama",
        "label": "本地 Ollama",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5-coder:7b",
        "icon": "fa5s.terminal",
        "color": "#7a7a85",
    },
    {
        "key": "openrouter",
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "anthropic/claude-sonnet-4.5",
        "icon": "fa5s.route",
        "color": "#8b5cf6",
    },
    {
        "key": "custom",
        "label": "自定义接口",
        "base_url": "",
        "model": "",
        "icon": "fa5s.plug",
        "color": "",
    },
)


def normalized(url: str) -> str:
    """Trims and unslashes a URL so endpoints compare regardless of spelling."""
    return (url or "").strip().rstrip("/")


def preset_by_key(key: str) -> dict[str, str] | None:
    for preset in PRESETS:
        if preset["key"] == key:
            return dict(preset)
    return None


def preset_for_url(base_url: str) -> dict[str, str] | None:
    target = normalized(base_url)
    if not target:
        return None
    for preset in PRESETS:
        if preset["key"] != "custom" and normalized(preset["base_url"]) == target:
            return dict(preset)
    return None


def preset_icon(profile) -> str:
    preset = preset_by_key(profile.preset) if profile.preset else None
    return (preset or {}).get("icon") or "fa5s.plug"


def preset_color(profile) -> str:
    preset = preset_by_key(profile.preset) if profile.preset else None
    return (preset or {}).get("color") or ""


__all__ = [
    "API_FORMAT_LABEL",
    "PRESETS",
    "normalized",
    "preset_by_key",
    "preset_color",
    "preset_for_url",
    "preset_icon",
]