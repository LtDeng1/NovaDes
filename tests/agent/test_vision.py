# -*- coding: utf-8 -*-
"""Image input projection, limits and config persistence (item 8)."""
from __future__ import annotations

import base64
import threading

from cq_editor.agent.attachments import (
    expand_attachments,
    format_attachment_token,
)
from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.context_budget import project_request
from cq_editor.agent.contracts import AgentConfig, ApprovalMode, ProviderConfig
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.messages import ChatMessage
from cq_editor.agent.model_options import INPUT_IMAGE, INPUT_TEXT, ModelOptions
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.profiles import ProviderProfile, apply_active
from cq_editor.agent.provider import ProviderDelta, ProviderDone
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.base import ToolRegistry

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _png(tmp_path, name="img.png", data=PNG):
    path = tmp_path / name
    path.write_bytes(data)
    return path


class _CaptureProvider:
    def __init__(self):
        self.seen = []

    def stream(self, messages, tools, config, cancel):
        self.seen.append(messages)
        yield ProviderDelta("收到")
        yield ProviderDone("stop")


def _loop(tmp_path, provider, vision):
    return AgentLoop(
        provider=provider,
        registry=ToolRegistry(),
        config=AgentConfig(
            provider=ProviderConfig(
                base_url="http://fake", model="fake", supports_vision=vision
            ),
            approval_mode=ApprovalMode.AUTO,
        ),
        sink=EventSink(EventLog()),
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: None,
        request_approval=lambda run_id, call, spec: True,
        context_provider=lambda: {
            "workspace_root": str(tmp_path),
            "document_id": "",
        },
        cancel=threading.Event(),
    )


def test_expand_attachments_marks_images_only_when_vision_is_enabled(tmp_path):
    path = _png(tmp_path)
    _, enabled = expand_attachments("@img.png 看一下", str(tmp_path), vision=True)
    assert enabled[0]["kind"] == "image"
    assert enabled[0]["path"] == str(path)

    text, disabled = expand_attachments("@img.png 看一下", str(tmp_path), vision=False)
    assert disabled[0]["kind"] == "file"
    assert "未启用视觉输入" in text


def test_expand_attachments_accepts_spaces_in_image_names(tmp_path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    name = "屏幕截图 2026-11-17 220332.png"
    path = _png(workspace, name=name)
    token = format_attachment_token(path, workspace)
    assert token == '@"{}"'.format(name)

    for text in (
        "@{} 根据图片建模".format(name),
        '{} 根据图片建模'.format(token),
        "@{} 根据图片建模".format(path.as_posix()),
    ):
        expanded, items = expand_attachments(text, str(workspace), vision=True)
        assert items[0]["kind"] == "image"
        assert items[0]["path"] == str(path.resolve())
        assert "未找到附件" not in expanded


def test_expand_attachments_accepts_absolute_and_file_uri_images(tmp_path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = _png(tmp_path, name="outside shot.png")

    token = format_attachment_token(outside, workspace)
    assert token.startswith('@"') and token.endswith('"')
    expanded, items = expand_attachments(
        "{} 看图".format(token), str(workspace), vision=True
    )
    assert items[0]["kind"] == "image"
    assert items[0]["path"] == str(outside.resolve())
    assert "未找到附件" not in expanded

    expanded, items = expand_attachments(
        "{} 看图".format(outside.as_uri()), str(workspace), vision=True
    )
    assert items[0]["path"] == str(outside.resolve())
    assert "未找到附件" not in expanded


def test_relative_attachments_stay_inside_the_workspace(tmp_path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    expanded, items = expand_attachments(
        "@../secret.txt 看一下", str(workspace), vision=True
    )
    assert items == []
    assert "未找到附件" in expanded


def test_message_images_round_trip_through_session(tmp_path):
    path = str(_png(tmp_path))
    message = ChatMessage(role="user", content="看图", images=[path])
    restored = ChatMessage.from_dict(message.to_dict())
    assert restored.images == [path]
    assert restored.to_openai()["_images"] == [path]

    session = AgentSession()
    session.append_user("看图", images=[path])
    loaded = AgentSession.from_dict(session.to_dict())
    assert loaded.messages[0].images == [path]


def test_projection_attaches_data_urls_for_vision_and_strips_otherwise(tmp_path):
    path = str(_png(tmp_path))
    messages = [ChatMessage(role="user", content="看图", images=[path])]

    enabled = project_request(messages, "system", vision=True)
    user = enabled.messages[-1]
    assert isinstance(user["content"], list)
    image_parts = [part for part in user["content"] if part["type"] == "image_url"]
    assert len(image_parts) == 1
    assert image_parts[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "_images" not in user

    disabled = project_request(messages, "system", vision=False)
    user = disabled.messages[-1]
    assert user["content"] == "看图"
    assert "_images" not in user


def test_vision_images_do_not_look_like_a_compaction(tmp_path):
    path = str(_png(tmp_path))
    projection = project_request(
        [ChatMessage(role="user", content="看图", images=[path])],
        "system",
        vision=True,
    )
    assert projection.stats.compacted is False
    assert projection.stats.message_chars_after > 0
    assert projection.stats.image_count == 1
    assert projection.stats.image_tokens > 0


def test_vision_reserves_context_for_images_and_prefers_the_current_turn(tmp_path):
    path = str(_png(tmp_path))
    messages = [
        ChatMessage(role="user", content="first", images=[path]),
        ChatMessage(role="user", content="latest", images=[path]),
    ]
    projection = project_request(
        messages, "system", vision=True, max_chars=8_000,
        max_output_tokens=100, context_window_tokens=10_000,
    )
    stats = projection.stats
    assert stats.image_count == stats.image_skipped_budget == 1
    assert stats.message_chars_after + stats.image_tokens * 4 <= stats.message_budget_chars
    assert not any(part["type"] == "image_url" for part in projection.messages[1]["content"])
    assert any(part["type"] == "image_url" for part in projection.messages[2]["content"])


def test_projection_caps_image_count_and_reports_oversized_files(tmp_path, monkeypatch):
    path = str(_png(tmp_path))
    messages = [ChatMessage(role="user", content="看图", images=[path] * 5)]
    projection = project_request(messages, "system", vision=True)
    parts = projection.messages[-1]["content"]
    assert len([p for p in parts if p["type"] == "image_url"]) == 4
    assert any("最多附加" in p.get("text", "") for p in parts if p["type"] == "text")

    import cq_editor.agent.images as images_module

    monkeypatch.setattr(images_module, "MAX_TOTAL_BYTES", 10)
    limited = project_request(
        [ChatMessage(role="user", content="看图", images=[path])],
        "system",
        vision=True,
    )
    parts = limited.messages[-1]["content"]
    assert not [p for p in parts if p["type"] == "image_url"]
    assert any("超过单张" in p.get("text", "") for p in parts if p["type"] == "text")


def test_loop_passes_vision_images_to_the_provider(tmp_path):
    _png(tmp_path)
    provider = _CaptureProvider()
    session = AgentSession(workspace=str(tmp_path))
    result = _loop(tmp_path, provider, vision=True).run(session, "@img.png 看图")

    assert result["status"] == "completed"
    user = [
        message for message in provider.seen[-1] if message.get("role") == "user"
    ][-1]
    assert isinstance(user["content"], list)
    assert any(part["type"] == "image_url" for part in user["content"])
    assert session.messages[0].images


def test_vision_flag_survives_profile_and_config_round_trip(tmp_path):
    profile = ProviderProfile(
        id="p1",
        name="视觉端点",
        base_url="http://example/v1",
        models=["vl-model"],
        active_model="vl-model",
        model_options={
            "vl-model": ModelOptions(input_types=[INPUT_TEXT, INPUT_IMAGE])
        },
    )
    config = AgentConfig(
        provider=ProviderConfig(),
        profiles=[profile],
        active_profile="p1",
    )
    apply_active(config)
    assert config.provider.supports_vision is True
    clone = ProviderProfile.from_dict(profile.to_dict())
    assert clone.options_for("vl-model").supports_vision is True

    store = AgentConfigStore(tmp_path / "config.json")
    assert store.save(config)
    loaded = store.load()
    assert loaded.provider.supports_vision is True
    assert loaded.profiles[0].options_for("vl-model").supports_vision is True
