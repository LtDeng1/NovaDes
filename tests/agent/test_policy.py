# -*- coding: utf-8 -*-
from __future__ import annotations

from cq_editor.agent.contracts import (
    ApprovalMode,
    ToolRisk,
    ToolSpec,
)
from cq_editor.agent.policy import ApprovalDecision, ApprovalPolicy


def spec(risk):
    return ToolSpec(name="t", description="d", parameters={}, risk=risk)


def test_read_tools_always_allowed():
    for mode in ApprovalMode:
        policy = ApprovalPolicy(mode)
        assert policy.decide(spec(ToolRisk.READ)) == ApprovalDecision.ALLOW


def test_ask_mode_asks_for_non_read():
    policy = ApprovalPolicy(ApprovalMode.ASK)
    assert policy.decide(spec(ToolRisk.WRITE)) == ApprovalDecision.ASK
    assert policy.decide(spec(ToolRisk.EXECUTE)) == ApprovalDecision.ASK


def test_auto_mode_allows_writes_but_asks_for_destructive():
    policy = ApprovalPolicy(ApprovalMode.AUTO)
    assert policy.decide(spec(ToolRisk.WRITE)) == ApprovalDecision.ALLOW
    assert policy.decide(spec(ToolRisk.EXECUTE)) == ApprovalDecision.ALLOW
    assert policy.decide(spec(ToolRisk.DESTRUCTIVE)) == ApprovalDecision.ASK


def test_plan_mode_denies_writes():
    policy = ApprovalPolicy(ApprovalMode.PLAN)
    assert policy.decide(spec(ToolRisk.WRITE)) == ApprovalDecision.DENY
    assert policy.decide(spec(ToolRisk.EXECUTE)) == ApprovalDecision.DENY


def test_policies_do_not_share_state():
    first = ApprovalPolicy()
    second = ApprovalPolicy(ApprovalMode.AUTO)
    first.set_mode(ApprovalMode.PLAN)
    assert second.mode == ApprovalMode.AUTO


def test_auto_mode_still_asks_before_cad_python_and_external_solvers():
    from cq_editor.agent.tools.cad import RunCurrentScriptTool, WriteAndRunTool
    from cq_editor.agent.tools.fea import RunFeaTool

    policy = ApprovalPolicy(ApprovalMode.AUTO)
    for tool in (RunCurrentScriptTool, WriteAndRunTool, RunFeaTool):
        assert policy.decide(tool.spec) == ApprovalDecision.ASK
