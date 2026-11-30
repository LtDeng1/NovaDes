# -*- coding: utf-8 -*-
"""Tool output budget, output schema and per-tool declarations (item 1)."""
from __future__ import annotations

import json

from cq_editor.agent.artifacts import ArtifactStore
from cq_editor.agent.contracts import (
    ToolCancelMode,
    ToolRisk,
    ToolSideEffectScope,
    ToolSpec,
)
from cq_editor.agent.tools.base import FunctionTool, registry_with
from cq_editor.agent.tools.registry import build_default_registry
from tool_contract_support import make_call, make_ctx, text_result


def test_output_budget_comes_from_the_spec(tmp_path):
    tool = FunctionTool(
        ToolSpec(
            name="big",
            description="d",
            parameters={},
            max_output_chars=1_000,
        ),
        lambda arguments, context: text_result("x" * 5_000),
    )
    context = make_ctx(tmp_path, artifacts=ArtifactStore(tmp_path / "artifacts"))
    result = registry_with(tool).execute(make_call("big"), context)
    payload = json.loads(result.content)
    assert payload["truncated"] is True
    assert payload["result_chars"] == 5_000
    assert payload["preview"].startswith("xxx")
    assert payload["artifact"]["chars"] == 5_000
    assert len(result.content) <= 1_000


def test_output_schema_is_validated(tmp_path):
    def good(arguments, context):
        return text_result(json.dumps({"ok": True, "value": 1}))

    def bad(arguments, context):
        return text_result(json.dumps({"ok": "yes"}))

    schema = {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "value": {"type": "integer"}},
        "required": ["ok"],
    }
    registry = registry_with(
        FunctionTool(
            ToolSpec(name="good", description="d", parameters={}, output_schema=schema),
            good,
        ),
        FunctionTool(
            ToolSpec(name="bad", description="d", parameters={}, output_schema=schema),
            bad,
        ),
    )
    assert registry.execute(make_call("good"), make_ctx(tmp_path)).is_error is False
    result = registry.execute(make_call("bad"), make_ctx(tmp_path))
    assert result.is_error
    assert "工具输出不符合声明" in result.content


def test_every_builtin_tool_declares_the_full_contract():
    specs = {spec.name: spec for spec in build_default_registry().specs()}
    assert specs
    for spec in specs.values():
        assert spec.timeout.seconds is not None, spec.name
        assert spec.max_output_chars > 0, spec.name
        assert isinstance(spec.cancellation.mode, ToolCancelMode), spec.name
        assert isinstance(spec.side_effect_scope, ToolSideEffectScope), spec.name

    assert specs["write_code"].side_effect_scope == ToolSideEffectScope.EDITOR
    assert specs["write_and_run"].side_effect_scope == ToolSideEffectScope.PROCESS
    assert specs["write_and_run"].cancellation.mode == ToolCancelMode.POLL
    assert specs["write_and_run"].timeout.seconds >= 600
    assert specs["read_file"].side_effect_scope == ToolSideEffectScope.NONE
    assert specs["write_text_file"].side_effect_scope == ToolSideEffectScope.WORKSPACE
    assert specs["read_artifact"].risk == ToolRisk.READ
    assert specs["read_artifact"].side_effect_scope == ToolSideEffectScope.SESSION
    assert specs["update_plan"].side_effect_scope == ToolSideEffectScope.SESSION
    assert specs["update_plan"].output_schema is not None