# -*- coding: utf-8 -*-
"""OpenAI-compatible model catalogue fetch and metadata parsing."""
from __future__ import annotations

import pytest
import requests

from cq_editor.agent.contracts import ProviderConfig
from cq_editor.agent.model_catalog import (
    RemoteModel,
    fetch_models,
    models_endpoint,
    parse_models,
)
from cq_editor.agent.model_options import INPUT_IMAGE, INPUT_TEXT, ModelOptions
from cq_editor.agent.provider import ProviderError


class _Response:
    def __init__(self, payload=None, status_code=200, text=""):
        self.payload = payload
        self.status_code = status_code
        self.text = text
        self.closed = False

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload

    def close(self):
        self.closed = True


class _Session:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append((url, headers, timeout))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def close(self):
        pass


def test_models_endpoint_accepts_base_or_chat_url():
    assert models_endpoint("https://x/v1") == "https://x/v1/models"
    assert (
        models_endpoint("https://x/v1/chat/completions")
        == "https://x/v1/models"
    )
    with pytest.raises(ProviderError):
        models_endpoint("")


def test_parse_models_accepts_openai_and_openrouter_shapes():
    payload = {
        "data": [
            {
                "id": "vision-model",
                "context_length": 128000,
                "top_provider": {"max_completion_tokens": 8192},
                "architecture": {"input_modalities": ["text", "image"]},
            },
            {"id": "text-model"},
            {"id": "vision-model"},
            {"id": ""},
            "string-model",
        ]
    }
    models = parse_models(payload)
    assert [model.id for model in models] == [
        "string-model",
        "text-model",
        "vision-model",
    ]
    vision = next(model for model in models if model.id == "vision-model")
    assert vision.context_window == 128000
    assert vision.max_tokens == 8192
    assert vision.input_types == [INPUT_TEXT, INPUT_IMAGE]
    text = next(model for model in models if model.id == "text-model")
    assert text.context_window == 0
    assert text.max_tokens == 0
    assert text.input_types == []


def test_parse_models_handles_a_bare_list_and_modalities_dict():
    models = parse_models(
        [
            {"id": "m", "max_model_len": 32768, "modalities": {"text": True, "image": True}},
        ]
    )
    assert models[0].context_window == 32768
    assert models[0].input_types == [INPUT_TEXT, INPUT_IMAGE]


def test_remote_model_builds_options_with_defaults():
    model = RemoteModel("m", context_window=64000, max_tokens=0, input_types=[])
    options = model.to_options(4096, [INPUT_TEXT])
    assert options == ModelOptions(
        context_window=64000, max_tokens=4096, input_types=[INPUT_TEXT]
    )


def test_fetch_models_sends_auth_and_parses_the_response():
    response = _Response({"data": [{"id": "m1"}, {"id": "m2"}]})
    session = _Session(response)
    config = ProviderConfig(
        base_url="https://x/v1",
        api_key="secret",
        extra_headers={"X-Trace": "1"},
    )
    models = fetch_models(config, session=session)
    assert [model.id for model in models] == ["m1", "m2"]
    url, headers, timeout = session.calls[0]
    assert url == "https://x/v1/models"
    assert headers["Authorization"] == "Bearer secret"
    assert headers["X-Trace"] == "1"
    assert timeout[0] == 10.0
    assert response.closed is True


def test_fetch_models_reports_http_and_connection_errors():
    session = _Session(_Response(status_code=401, text="unauthorized"))
    with pytest.raises(ProviderError) as error:
        fetch_models(
            ProviderConfig(base_url="https://x/v1", api_key="bad"),
            session=session,
        )
    assert "认证失败" in str(error.value)

    session = _Session(requests.ConnectionError("offline"))
    with pytest.raises(ProviderError) as error:
        fetch_models(ProviderConfig(base_url="https://x/v1"), session=session)
    assert "无法连接模型服务" in str(error.value)


def test_fetch_models_rejects_invalid_json():
    session = _Session(_Response(ValueError("not json")))
    with pytest.raises(ProviderError) as error:
        fetch_models(ProviderConfig(base_url="https://x/v1"), session=session)
    assert "JSON" in str(error.value)