# -*- coding: utf-8 -*-
"""Risk-based approval policy for agent tools.

The policy only reads the risk declared by each tool.  It never guesses from
the tool name, so adding a new write/execute tool requires an explicit risk
declaration in its :class:`ToolSpec`.
"""
from __future__ import annotations

from .contracts import ApprovalMode, ToolRisk, ToolSideEffectScope, ToolSpec


class ApprovalDecision:
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class ApprovalPolicy:
    def __init__(self, mode: ApprovalMode = ApprovalMode.ASK):
        self.mode = mode

    def set_mode(self, mode: ApprovalMode) -> None:
        self.mode = mode

    def decide(self, spec: ToolSpec) -> str:
        risk = spec.risk
        if risk == ToolRisk.READ:
            return ApprovalDecision.ALLOW
        if self.mode == ApprovalMode.PLAN:
            return ApprovalDecision.DENY
        if self.mode == ApprovalMode.AUTO:
            # The CAD worker executes Python with the desktop user's access.
            if risk == ToolRisk.DESTRUCTIVE or (
                risk == ToolRisk.EXECUTE
                and spec.side_effect_scope == ToolSideEffectScope.PROCESS
            ):
                return ApprovalDecision.ASK
            return ApprovalDecision.ALLOW
        if self.mode == ApprovalMode.ASK:
            return ApprovalDecision.ASK
        return ApprovalDecision.ASK
