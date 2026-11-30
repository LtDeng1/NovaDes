# -*- coding: utf-8 -*-
"""Pass rates and cost metrics for the closed-loop agent eval."""
from __future__ import annotations

from typing import Any


def _pct(part: int, total: int) -> float:
    return round(100.0 * part / total, 2) if total else 0.0


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 2) if values else 0.0


def metrics(samples: list[dict[str, Any]]) -> dict[str, Any]:
    executed = [item for item in samples if not item.get("skipped")]
    clean = [item for item in executed if not item.get("forced_cancel")]
    first = sum(1 for item in clean if item.get("first_pass"))
    repaired = sum(1 for item in executed if item.get("repaired_pass"))
    passed = sum(1 for item in executed if item.get("passed"))
    first_failed = len(clean) - first
    repair_attempted = sum(
        1 for item in executed if int(item.get("repair_attempts") or 0) > 0
    )
    cancel = sum(1 for item in executed if item.get("cancel_triggered"))
    cancel_ok = sum(1 for item in executed if item.get("cancel_recovered"))
    return {
        "samples": len(samples),
        "executed": len(executed),
        "skipped": len(samples) - len(executed),
        "passed": passed,
        "first_pass": first,
        "first_failed": first_failed,
        "first_pass_evaluable": len(clean),
        "repaired_pass": repaired,
        "first_pass_rate": _pct(first, len(clean)),
        "repaired_pass_rate": _pct(repaired, repair_attempted),
        "repair_attempted": repair_attempted,
        "final_pass_rate": _pct(passed, len(executed)),
        "cancel_triggered": cancel,
        "cancel_recovered": cancel_ok,
        "cancel_recovery_rate": _pct(cancel_ok, cancel),
        "mean_tool_steps": _mean(
            [
                sum(float(a.get("tool_steps") or 0) for a in item["attempts"])
                for item in executed
            ]
        ),
        "mean_tokens": _mean(
            [
                sum(float(a.get("tokens") or 0) for a in item["attempts"])
                for item in executed
            ]
        ),
        "mean_duration_ms": _mean(
            [float(item.get("duration_ms") or 0) for item in executed]
        ),
    }


def summarize(samples: list[dict[str, Any]]) -> dict[str, Any]:
    by_case: dict[str, Any] = {}
    by_model: dict[str, Any] = {}
    for key, bucket in (("case", by_case), ("model", by_model)):
        names = sorted({str(item.get(key) or "") for item in samples})
        for name in names:
            grouped = [item for item in samples if str(item.get(key) or "") == name]
            bucket[name] = metrics(grouped)
    for name, value in by_case.items():
        group = next(item for item in samples if str(item.get("case")) == name)
        value["category"] = group.get("category") or ""
    return {"overall": metrics(samples), "by_case": by_case, "by_model": by_model}


__all__ = ["metrics", "summarize"]