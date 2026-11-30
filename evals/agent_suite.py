# -*- coding: utf-8 -*-
"""Loading and validation for the closed-loop agent capability suite.

Generation prompts and acceptance criteria live in separate files on purpose:
the model only ever sees the prompt (and any referenced assets), while the
evaluator measures the final model against criteria that never entered the
conversation.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_CASES = HERE / "prompt_cases.json"
DEFAULT_ACCEPTANCE = HERE / "prompt_acceptance.json"
MAX_REPAIR_ATTEMPTS = 5


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _inside(root: Path, relative: str) -> Path:
    target = (root / str(relative)).resolve()
    target.relative_to(root.resolve())
    return target


def _case_assets(case: dict[str, Any], root: Path) -> list[Path]:
    assets = case.get("assets") or []
    if not isinstance(assets, list):
        raise ValueError("案例 {} 的 assets 必须是数组".format(case.get("id")))
    paths = []
    for item in assets:
        path = _inside(root, str(item))
        if not path.is_file():
            raise ValueError("案例 {} 的资产不存在：{}".format(case.get("id"), item))
        paths.append(path)
    return paths


def load_suite(
    cases_path: str | Path | None = None,
    acceptance_path: str | Path | None = None,
    filter_text: str = "",
) -> list[dict[str, Any]]:
    """Returns merged, validated cases; raises ``ValueError`` on bad input."""
    cases_file = Path(cases_path or DEFAULT_CASES).expanduser().resolve()
    acceptance_file = Path(
        acceptance_path or DEFAULT_ACCEPTANCE
    ).expanduser().resolve()
    payload = _read_json(cases_file)
    acceptance_payload = _read_json(acceptance_file)
    raw_cases = payload.get("cases") if isinstance(payload, dict) else None
    accepted = (
        acceptance_payload.get("cases")
        if isinstance(acceptance_payload, dict)
        else None
    )
    if not isinstance(raw_cases, list) or not isinstance(accepted, dict):
        raise ValueError("案例文件必须是 {cases: [...]}，验收文件必须是 {cases: {...}}")

    root = cases_file.parent
    suite: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in raw_cases:
        if not isinstance(raw, dict):
            raise ValueError("案例条目必须是对象")
        case = dict(raw)
        case_id = str(case.get("id") or "").strip()
        if not case_id:
            raise ValueError("案例缺少 id")
        if case_id in seen:
            raise ValueError("案例 id 重复：{}".format(case_id))
        seen.add(case_id)
        if "checks" in case or "clearances" in case:
            # This is the central separation guarantee: criteria must not be
            # smuggled into the file that also feeds the model.
            raise ValueError(
                "案例 {} 含验收字段；请放入验收文件".format(case_id)
            )
        prompt = str(case.get("prompt") or "").strip()
        raw_turns = case.get("turns")
        turns: list[str] = []
        if raw_turns is not None:
            if not isinstance(raw_turns, list):
                raise ValueError("案例 {} 的 turns 必须是数组".format(case_id))
            turns = [str(item or "").strip() for item in raw_turns]
            if any(not item for item in turns):
                raise ValueError("案例 {} 的 turns 不能为空".format(case_id))
        prompt = prompt or (turns[0] if turns else "")
        if not prompt:
            raise ValueError("案例 {} 缺少 prompt".format(case_id))
        entry = accepted.get(case_id)
        if not isinstance(entry, dict) or not entry.get("checks"):
            raise ValueError("案例 {} 缺少验收条件".format(case_id))
        turn_checks = entry.get("turn_checks") or []
        if turn_checks:
            if not turns or len(turn_checks) != len(turns):
                raise ValueError(
                    "案例 {} 的 turn_checks 必须与 turns 一一对应".format(case_id)
                )
            if any(
                not isinstance(item, list) or not item for item in turn_checks
            ):
                raise ValueError(
                    "案例 {} 的 turn_checks 每项必须是非空数组".format(case_id)
                )
        export = entry.get("export")
        if export is not None and not isinstance(export, dict):
            raise ValueError("案例 {} 的 export 必须是对象".format(case_id))
        source = str(case.get("source") or "")
        source_file = str(case.get("source_file") or "").strip()
        if source_file:
            path = _inside(root, source_file)
            source = path.read_text(encoding="utf-8")
        case.update(
            {
                "id": case_id,
                "category": str(case.get("category") or "uncategorized"),
                "prompt": prompt,
                "turns": turns,
                "turn_checks": [list(item) for item in turn_checks],
                "export": dict(export) if isinstance(export, dict) else None,
                "source": source,
                "checks": list(entry.get("checks") or []),
                "clearances": list(entry.get("clearances") or []),
                "repair_attempts": max(
                    0,
                    min(
                        MAX_REPAIR_ATTEMPTS,
                        int(case.get("repair_attempts", 1) or 0),
                    ),
                ),
                "requires_vision": bool(case.get("requires_vision")),
                "cancel_on_tool": str(case.get("cancel_on_tool") or ""),
                "recovery_prompt": str(case.get("recovery_prompt") or ""),
                "asset_paths": _case_assets(case, root),
            }
        )
        suite.append(case)

    extra = sorted(set(accepted) - seen)
    if extra:
        raise ValueError("验收文件含未知案例：{}".format("、".join(extra)))
    needle = str(filter_text or "").strip().casefold()
    if needle:
        suite = [
            case
            for case in suite
            if needle in case["id"].casefold()
            or needle in case["category"].casefold()
        ]
    return suite


def find_case(suite: list[dict[str, Any]], case_id: str) -> dict[str, Any] | None:
    return next((case for case in suite if case["id"] == case_id), None)


def case_from_replay(
    payload: dict[str, Any], suite: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Rebuilds one case from a replay record, preserving recorded criteria."""
    case_id = str(payload.get("case") or "").strip()
    prompt = str(payload.get("prompt") or "").strip()
    checks = payload.get("checks")
    if not case_id or not prompt or not isinstance(checks, list) or not checks:
        raise ValueError("replay 记录缺少 case/prompt/checks")
    original = find_case(suite or [], case_id) or {}
    return {
        "id": case_id,
        "category": str(payload.get("category") or "replay"),
        "prompt": prompt,
        "turns": list(payload.get("turns") or []),
        "turn_checks": list(payload.get("turn_checks") or []),
        "export": payload.get("export"),
        "source": str(payload.get("source") or ""),
        "checks": list(checks),
        "clearances": list(payload.get("clearances") or []),
        "repair_attempts": max(
            0, min(MAX_REPAIR_ATTEMPTS, int(payload.get("repair_attempts") or 0))
        ),
        "requires_vision": bool(payload.get("requires_vision")),
        "cancel_on_tool": str(payload.get("cancel_on_tool") or ""),
        "recovery_prompt": str(payload.get("recovery_prompt") or ""),
        "asset_paths": list(original.get("asset_paths") or []),
    }


__all__ = [
    "DEFAULT_ACCEPTANCE",
    "DEFAULT_CASES",
    "case_from_replay",
    "find_case",
    "load_suite",
]