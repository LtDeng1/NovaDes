# -*- coding: utf-8 -*-
"""Dispatch one process's DFM rules; each process lives in its own module."""
from __future__ import annotations

from typing import Any

from .rules_common import PROCESSES, common_findings
from .rules_cnc import cnc_findings
from .rules_molding import molding_findings
from .rules_printing import printing_findings
from .rules_sheet import sheet_findings
from .types import Finding


def process_findings(
    process: str, totals: dict[str, Any], options: dict[str, Any]
) -> list[Finding]:
    if process == "cnc":
        return cnc_findings(totals, options)
    if process == "sheet":
        return sheet_findings(totals, options)
    if process == "molding":
        return molding_findings(totals, options)
    if process == "printing":
        return printing_findings(totals, options)
    raise ValueError("未知工艺：{}".format(process))


__all__ = ["PROCESSES", "common_findings", "process_findings"]