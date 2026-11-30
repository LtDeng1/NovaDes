# -*- coding: utf-8 -*-
"""Long-task compaction keeps constraints, prohibitions and script version.

The loop extracts structured constraints from the original prompt, compacts a
long history before the next request, and must still show the key dimensions,
the prohibition, the unfinished plan step and the current script digest.  The
same fields must survive a session reload, because a resumed task compacts
again from the persisted session.
"""
from __future__ import annotations

import hashlib
import json
import threading

from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolCall,
    ToolResult,
)
from cq_editor.agent.events import EventLog, EventSink, EventType
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.plan import PlanStep
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry
from evals.agent_host import EvalCadHost
from fault_support import ScriptedProvider, done

PROMPT = "单位 mm；底板长 120、宽 80、厚 3；禁止在顶面开孔。"
CODE = "from build123d import *\nPART = 1\n"


def _round(session, index, code_size=3_000, traceback_size=100):
    session.append_user("第{}轮：继续调整孔位。".format(index))
    session.append_assistant(
        "尝试第{}版".format(index),
        [
            ToolCall(
                id="call-{}".format(index),
                name="write_and_run",
                arguments={"code": "A" * code_size, "summary": "attempt"},
            )
        ],
    )
    session.append_tool_result(
        ToolResult(
            call_id="call-{}".format(index),
            name="write_and_run",
            content=json.dumps(
                {
                    "ok": False,
                    "summary": "ValueError: bad geometry",
                    "line": 2,
                    "traceback": "frame\n" * traceback_size,
                }
            ),
            is_error=True,
        )
    )


def _summary(provider):
    for message in provider.requests[0]:
        content = message.get("content")
        if isinstance(content, str) and "历史上下文摘要" in content:
            return content
    return ""


def test_compaction_keeps_dimensions_prohibition_script_version_and_plan(tmp_path):
    session = AgentSession(workspace=str(tmp_path))
    session.merge_design_constraints(PROMPT)
    session.set_plan(
        [
            PlanStep(id="1", title="读取脚本", status="completed"),
            PlanStep(id="2", title="修复孔阵列", status="in_progress"),
        ]
    )
    for index in range(8):
        _round(session, index)

    host = EvalCadHost(tmp_path, CODE)
    provider = ScriptedProvider([done("继续修复")])
    sink = EventSink(EventLog())
    events = []
    sink.listener = events.append
    loop = AgentLoop(
        provider=provider,
        registry=build_default_registry(),
        config=AgentConfig(
            provider=ProviderConfig(
                base_url="http://fake", model="fake-model", max_tokens=4_096
            ),
            approval_mode=ApprovalMode.AUTO,
            max_steps=2,
            max_context_chars=27_000,
        ),
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: None,
        request_approval=lambda run_id, call, spec: True,
        context_provider=host.get_state,
        cancel=threading.Event(),
    )

    result = loop.run(session, "继续修复孔阵列")

    assert result["status"] == "completed"
    compacted = [
        event
        for event in events
        if event.type == EventType.CONTEXT_COMPACTED
        and event.data["stats"]["compacted"]
    ]
    assert compacted
    summary = _summary(provider)
    assert summary
    assert "结构化设计约束" in summary
    assert "关键尺寸" in summary
    assert "长=120" in summary and "宽=80" in summary and "厚=3" in summary
    assert "禁止事项" in summary and "禁止在顶面开孔" in summary
    assert "未完成步骤" in summary and "修复孔阵列" in summary
    assert "读取脚本" not in summary
    digest = hashlib.sha1(CODE.encode("utf-8")).hexdigest()[:8]
    assert "当前脚本版本" in summary
    assert "model.py" in summary
    assert "版本 {}".format(digest) in summary

    restored = AgentSession.from_dict(session.to_dict())
    constraints = restored.design_constraints
    assert "禁止在顶面开孔" in constraints["prohibitions"]
    dimensions = {(item["label"], item["value"]) for item in constraints["dimensions"]}
    assert ("长", "120") in dimensions
    assert ("宽", "80") in dimensions
    assert ("厚", "3") in dimensions
    assert restored.plan[1].title == "修复孔阵列"