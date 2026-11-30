# -*- coding: utf-8 -*-
"""Loop-level completion contract: nudge once, then honest terminal status."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import (
    ToolCall,
    ToolResult,
    ToolSpec,
)
from cq_editor.agent.events import EventType
from cq_editor.agent.provider import ProviderDelta, ProviderDone, ProviderToolCalls
from cq_editor.agent.revisions import code_revision
from cq_editor.agent.tools.base import FunctionTool, ToolRegistry
from cq_editor.agent.tools.registry import build_default_registry
from loop_support import CODE, make_loop


def _spec(name):
    return ToolSpec(
        name=name,
        description=name,
        parameters={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    )


def _version(cad, stale=False):
    current = code_revision(cad.code)
    return {
        "script_revision": current + "-new" if stale else current,
        "model_revision": cad.last_success_revision or current,
        "model_current": not stale,
        "version_verified": True,
    }


def _registry(*, accept=True, stale=False):
    """Real run/write tools plus deterministic geometry/acceptance verdicts."""
    base = build_default_registry()
    registry = ToolRegistry()
    for name in ("write_and_run", "run_current_script"):
        registry.register(base.get(name))

    def geometry_tool(arguments, ctx):
        payload = {
            "ok": True,
            "objects": [{"name": "part"}],
            "has_findings": [],
            "errors": [],
            "truncated": False,
            "model_version": _version(ctx.cad, stale),
        }
        return ToolResult(call_id="", name="", content=json.dumps(payload))

    def acceptance_tool(arguments, ctx):
        payload = {
            "ok": accept and not stale,
            "acceptance": {
                "ok": accept and not stale,
                "total": 3,
                "passed": 3 if accept else 1,
            },
            "totals": {"valid": 1},
            "truncated": False,
            "model_version": _version(ctx.cad, stale),
        }
        if stale:
            payload["stale_model"] = True
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(payload),
            is_error=not payload["ok"],
        )

    registry.register(FunctionTool(_spec("check_geometry"), geometry_tool))
    registry.register(FunctionTool(_spec("check_acceptance"), acceptance_tool))
    return registry


def _call(name, arguments=None):
    return ToolCall(id="call_" + name, name=name, arguments=arguments or {})


def _hidden(session):
    return [message for message in session.messages if message.meta.get("hidden")]


def _types(events):
    return [event.type for event in events]


def test_nudge_then_completed_with_three_verdicts(tmp_path):
    scripts = [
        [
            ProviderToolCalls(
                [_call("write_and_run", {"code": CODE, "summary": "box"})]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("完成了。"), ProviderDone("stop")],
        [
            ProviderToolCalls(
                [_call("check_geometry"), _call("check_acceptance")]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("验收也通过了。"), ProviderDone("stop")],
    ]
    loop, host, session, events, provider = make_loop(
        tmp_path, scripts, registry=_registry()
    )
    result = loop.run(session, "画一个 10x20x30 的盒子")
    assert result["status"] == "completed"
    assert host.runs == 1
    completion = result["completion"]
    assert completion["generation"]["state"] == "passed"
    assert completion["geometry"]["state"] == "passed"
    assert completion["constraints"]["state"] == "passed"
    assert completion["nudges"] == 1
    assert len(_hidden(session)) == 1
    types = _types(events)
    assert types.count(EventType.COMPLETION_INCOMPLETE) == 1
    assert types.count(EventType.RUN_COMPLETED) == 1
    assert EventType.RUN_INCOMPLETE not in types
    done = [event for event in events if event.type == EventType.RUN_COMPLETED][0]
    assert done.data["notice"] == "任务完成 · 生成成功 · 几何通过 · 用户约束通过"
    nudge = [e for e in events if e.type == EventType.COMPLETION_INCOMPLETE][0]
    assert "任务未完成" in nudge.data["message"]
    assert provider.calls == 4


def test_failed_acceptance_ends_incomplete_after_one_nudge(tmp_path):
    scripts = [
        [
            ProviderToolCalls(
                [_call("write_and_run", {"code": CODE, "summary": "box"})]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("完成了。"), ProviderDone("stop")],
        [
            ProviderToolCalls(
                [_call("check_geometry"), _call("check_acceptance")]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("尺寸可能略小，但先这样。"), ProviderDone("stop")],
    ]
    loop, host, session, events, provider = make_loop(
        tmp_path, scripts, registry=_registry(accept=False)
    )
    result = loop.run(session, "画一个 10x20x30 的盒子")
    assert result["status"] == "incomplete"
    completion = result["completion"]
    assert completion["generation"]["state"] == "passed"
    assert completion["geometry"]["state"] == "passed"
    assert completion["constraints"]["state"] == "failed"
    assert completion["missing"] == ["constraints"]
    # Exactly one repair nudge; a model that ignores it cannot loop forever.
    assert completion["nudges"] == 1
    assert len(_hidden(session)) == 1
    assert provider.calls == 4
    types = _types(events)
    assert types.count(EventType.COMPLETION_INCOMPLETE) == 1
    assert types.count(EventType.RUN_INCOMPLETE) == 1
    assert EventType.RUN_COMPLETED not in types
    final = [e for e in events if e.type == EventType.RUN_INCOMPLETE][0]
    assert "用户约束验收未通过" in final.data["message"]


def test_stale_model_version_ends_incomplete(tmp_path):
    scripts = [
        [
            ProviderToolCalls(
                [_call("write_and_run", {"code": CODE, "summary": "box"})]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("完成了。"), ProviderDone("stop")],
        [
            ProviderToolCalls(
                [_call("check_geometry"), _call("check_acceptance")]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("旧结果也算通过。"), ProviderDone("stop")],
    ]
    loop, _host, session, events, _provider = make_loop(
        tmp_path, scripts, registry=_registry(stale=True)
    )
    result = loop.run(session, "画一个 10x20x30 的盒子")
    assert result["status"] == "incomplete"
    completion = result["completion"]
    assert completion["generation"]["state"] == "passed"
    assert completion["geometry"]["state"] == "stale"
    assert completion["constraints"]["state"] == "stale"
    assert completion["missing"] == ["geometry", "constraints"]
    assert EventType.RUN_INCOMPLETE in _types(events)


def test_read_only_check_is_exempt_even_when_acceptance_fails(tmp_path):
    scripts = [
        [
            ProviderToolCalls([_call("check_acceptance")]),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("用户约束未通过。"), ProviderDone("stop")],
    ]
    loop, host, session, events, provider = make_loop(
        tmp_path, scripts, registry=_registry(accept=False)
    )
    result = loop.run(session, "检查当前模型是否符合 10x20x30")
    assert host.runs == 0
    assert result["status"] == "completed"
    completion = result["completion"]
    assert completion["required"] is False
    assert completion["constraints"]["state"] == "failed"
    assert completion["missing"] == []
    assert _hidden(session) == []
    assert provider.calls == 2
    types = _types(events)
    assert EventType.COMPLETION_INCOMPLETE not in types
    done = [e for e in events if e.type == EventType.RUN_COMPLETED][0]
    assert done.data["notice"] == ""


def test_modification_without_user_dimensions_needs_run_and_geometry(tmp_path):
    scripts = [
        [
            ProviderToolCalls(
                [
                    _call("write_and_run", {"code": CODE, "summary": "box"}),
                    _call("check_geometry"),
                ]
            ),
            ProviderDone("tool_calls"),
        ],
        [ProviderDelta("已生成并检查。"), ProviderDone("stop")],
    ]
    loop, _host, session, events, provider = make_loop(
        tmp_path, scripts, registry=_registry()
    )
    result = loop.run(session, "画一个盒子")
    assert result["status"] == "completed"
    completion = result["completion"]
    assert completion["constraints"]["state"] == "not_required"
    assert completion["notice"] == "任务完成 · 生成成功 · 几何通过 · 用户约束不适用"
    assert _hidden(session) == []
    assert provider.calls == 2
    assert EventType.COMPLETION_INCOMPLETE not in _types(events)