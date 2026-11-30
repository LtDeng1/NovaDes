# -*- coding: utf-8 -*-
"""Sample orchestration for the closed-loop agent capability eval.

A sample = one model × prompt × seed.  It runs the real agent loop, optionally
recovers from a cancellation, retries after independent acceptance failures,
and always measures the final BREP independently.
"""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from cq_editor.agent.session import AgentSession

from .agent_host import EvalCadHost
from .agent_sample_record import attempt_record, failure_feedback
from .agent_turn import config_for_model, run_turn
from .export_verify import verify_export


def run_sample(
    case: dict[str, Any],
    config: Any,
    provider: Any,
    workspace: str | Path,
    model: str,
    seed: int | None,
    repair_attempts: int | None = None,
    snapshot: bool = True,
    deep: bool = True,
    host_timeout: float = 300.0,
) -> dict[str, Any]:
    """Runs one model/case/seed sample; the caller owns the workspace."""
    workspace = Path(workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    for relative, source in zip(case.get("assets") or [], case.get("asset_paths") or []):
        target = (workspace / relative).resolve()
        target.relative_to(workspace)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    host = EvalCadHost(workspace, case.get("source") or "", timeout=host_timeout)
    session = AgentSession(workspace=str(workspace))
    attempts: list[dict[str, Any]] = []
    started = time.perf_counter()

    def attempt(
        kind: str,
        text: str,
        checks: list[dict[str, Any]] | None = None,
        cancel_tool: str = "",
    ) -> dict[str, Any]:
        turn = run_turn(
            host,
            session,
            config,
            provider,
            text,
            cancel_on_tool=cancel_tool,
        )
        record = attempt_record(
            len(attempts),
            kind,
            text,
            turn,
            session,
            host,
            checks if checks is not None else case["checks"],
            case.get("clearances") or [],
            deep,
            snapshot,
        )
        attempts.append(record)
        return record

    turns = [str(item) for item in case.get("turns") or []]
    turn_checks = list(case.get("turn_checks") or [])
    if turns:
        for index, text in enumerate(turns):
            checks = (
                turn_checks[index]
                if index < len(turn_checks)
                else case["checks"]
            )
            attempt(
                "turn_{}".format(index + 1),
                text,
                checks,
                (case.get("cancel_on_tool") or "") if index == 0 else "",
            )
        first_turn_ok = all(
            item["evaluation"].get("ok") for item in attempts
        )
    else:
        first = attempt(
            "initial", case["prompt"], cancel_tool=case.get("cancel_on_tool") or ""
        )
        if first["cancelled"]:
            attempt(
                "recovery",
                case.get("recovery_prompt") or "继续刚才的任务并完成验收。",
            )
        first_turn_ok = bool(
            attempts[0]["evaluation"].get("ok") and not attempts[0]["cancelled"]
        )
    budget = (
        int(case.get("repair_attempts", 1))
        if repair_attempts is None
        else max(0, int(repair_attempts))
    )
    while not attempts[-1]["evaluation"].get("ok") and budget > 0:
        attempt("repair", failure_feedback(attempts[-1]["evaluation"]))
        budget -= 1

    export_spec = case.get("export")
    export_check = (
        verify_export(host, export_spec, case["checks"])
        if isinstance(export_spec, dict)
        else None
    )
    export_ok = True if export_check is None else bool(export_check.get("ok"))
    steps_ok = first_turn_ok
    final = attempts[-1]["evaluation"]
    if export_check is not None:
        final = {**final, "export_check": export_check}
    repairs = sum(1 for item in attempts if item["kind"] == "repair")
    # Per-turn checks are diagnostic: a repair after an earlier failed turn can
    # still deliver a correct final model.  They gate ``first_pass``, not the
    # final verdict.
    passed = bool(final.get("ok") and export_ok)
    first_pass = bool(
        first_turn_ok
        and passed
        and not repairs
        and not attempts[0]["cancelled"]
    )
    return {
        "case": case["id"],
        "category": case["category"],
        "model": model,
        "seed": seed,
        "case_spec": {
            "id": case["id"],
            "category": case["category"],
            "prompt": case["prompt"],
            "turns": turns,
            "turn_checks": turn_checks,
            "export": dict(export_spec) if isinstance(export_spec, dict) else None,
            "source": case.get("source") or "",
            "assets": list(case.get("assets") or []),
            "checks": list(case["checks"]),
            "clearances": list(case.get("clearances") or []),
            "repair_attempts": int(case.get("repair_attempts", 1)),
            "requires_vision": bool(case.get("requires_vision")),
            "cancel_on_tool": str(case.get("cancel_on_tool") or ""),
            "recovery_prompt": str(case.get("recovery_prompt") or ""),
        },
        "workspace": str(workspace),
        "attempts": attempts,
        "turns": turns,
        "turn_checks": turn_checks,
        "export": dict(export_spec) if isinstance(export_spec, dict) else None,
        "export_check": export_check,
        "steps_ok": steps_ok,
        "first_pass": first_pass,
        "repaired_pass": bool(not first_pass and passed and repairs > 0),
        "passed": passed,
        "forced_cancel": bool(case.get("cancel_on_tool")),
        "cancel_triggered": any(item["cancel_triggered"] for item in attempts),
        "cancel_recovered": bool(
            any(item["cancelled"] for item in attempts)
            and passed
            and attempts[-1]["status"] not in ("cancelled", "failed", "paused")
            and int(attempts[-1].get("tool_steps") or 0) > 0
        ),
        "repair_attempts": repairs,
        "final_evaluation": final,
        "final_script": host.code,
        "final_model_version": host.model_version(),
        "screenshot": attempts[-1].get("screenshot") or "",
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "skipped": False,
    }


def _skipped(case: dict[str, Any], model: str, seed: int | None) -> dict[str, Any]:
    return {
        "case": case["id"],
        "category": case["category"],
        "model": model,
        "seed": seed,
        "case_spec": {
            "id": case["id"],
            "category": case["category"],
            "prompt": case.get("prompt") or "",
            "turns": list(case.get("turns") or []),
            "turn_checks": list(case.get("turn_checks") or []),
            "export": case.get("export"),
            "source": case.get("source") or "",
            "assets": list(case.get("assets") or []),
            "checks": list(case.get("checks") or []),
            "clearances": list(case.get("clearances") or []),
            "repair_attempts": int(case.get("repair_attempts", 1) or 0),
            "requires_vision": bool(case.get("requires_vision")),
            "cancel_on_tool": str(case.get("cancel_on_tool") or ""),
            "recovery_prompt": str(case.get("recovery_prompt") or ""),
        },
        "attempts": [],
        "turns": list(case.get("turns") or []),
        "turn_checks": list(case.get("turn_checks") or []),
        "export": case.get("export"),
        "export_check": None,
        "steps_ok": False,
        "first_pass": False,
        "repaired_pass": False,
        "passed": False,
        "cancel_triggered": False,
        "cancel_recovered": False,
        "forced_cancel": bool(case.get("cancel_on_tool")),
        "skipped": True,
        "skip_reason": "vision_required",
        "final_evaluation": {},
        "final_script": "",
        "final_model_version": {},
        "screenshot": "",
        "duration_ms": 0,
    }


def run_suite(
    suite: list[dict[str, Any]],
    config: Any,
    models: list[str],
    seeds: list[int | None],
    provider_factory: Callable[[str, int | None], Any],
    repair_attempts: int | None = None,
    snapshot: bool = True,
    deep: bool = True,
    host_timeout: float = 300.0,
    on_sample: Callable[[dict[str, Any], Path], None] | None = None,
    work_root: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Loops model × case × seed; ``on_sample`` runs before the workspace dies."""
    results: list[dict[str, Any]] = []
    root = Path(work_root) if work_root else Path(tempfile.gettempdir())
    root.mkdir(parents=True, exist_ok=True)
    for model in models:
        current = config_for_model(config, model)
        for case in suite:
            for seed in seeds:
                if (
                    case.get("requires_vision")
                    and not current.provider.supports_vision
                ):
                    results.append(_skipped(case, model, seed))
                    continue
                workspace = Path(
                    tempfile.mkdtemp(prefix="novades-agent-eval-", dir=str(root))
                )
                try:
                    sample = run_sample(
                        case,
                        current,
                        provider_factory(model, seed),
                        workspace,
                        model,
                        seed,
                        repair_attempts=repair_attempts,
                        snapshot=snapshot,
                        deep=deep,
                        host_timeout=host_timeout,
                    )
                    if on_sample is not None:
                        on_sample(sample, workspace)
                finally:
                    shutil.rmtree(workspace, ignore_errors=True)
                results.append(sample)
    return results


__all__ = [
    "config_for_model",
    "run_sample",
    "run_suite",
    "run_turn",
]