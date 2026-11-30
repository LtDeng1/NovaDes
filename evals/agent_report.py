# -*- coding: utf-8 -*-
"""Artifacts and replay records for the closed-loop agent eval.

Every sample gets its own directory holding the conversation, events, final
script, independent geometry/acceptance report, screenshots and model version.
A ``replay.json`` is written next to them so one failed sample can be replayed
with the exact prompt, criteria, source and assets that produced it.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

_UNSAFE = re.compile(r"[^0-9A-Za-z._-]+")


def _dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )


def _slug(text: Any) -> str:
    value = _UNSAFE.sub("_", str(text or "")).strip("._-")
    return value[:80] or "item"


def _unique(folder: Path) -> Path:
    if not folder.exists():
        return folder
    for index in range(2, 10_000):
        candidate = folder.with_name(folder.name + "-{}".format(index))
        if not candidate.exists():
            return candidate
    raise RuntimeError("无法为评测产物创建唯一目录")


def _copy(source: str | Path | None, target: Path) -> bool:
    if not source:
        return False
    path = Path(source)
    if not path.is_file():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)
    return True


def _attempt_payload(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: record.get(key)
        for key in (
            "status",
            "completion",
            "cancelled",
            "cancel_triggered",
            "tool_steps",
            "tool_names",
            "tokens",
            "usage",
            "duration_ms",
        )
    }


def _write_attempt(folder: Path, record: dict[str, Any]) -> None:
    _dump(folder / "conversation.json", record.get("messages") or [])
    events = record.get("events") or []
    (folder / "events.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False, default=str) for item in events),
        encoding="utf-8",
    )
    _dump(folder / "trace.json", record.get("trace") or {})
    _dump(folder / "result.json", _attempt_payload(record))
    (folder / "script.py").write_text(str(record.get("script") or ""), encoding="utf-8")
    evaluation = record.get("evaluation") or {}
    _dump(
        folder / "geometry.json",
        {key: value for key, value in evaluation.items()
         if key not in ("acceptance", "clearances")},
    )
    _dump(folder / "acceptance.json", evaluation.get("acceptance") or {})
    _dump(folder / "clearances.json", evaluation.get("clearances") or [])
    _dump(folder / "model_version.json", record.get("model_version") or {})
    _copy(record.get("screenshot"), folder / "screenshot.png")


def _copy_assets(folder: Path, sample: dict[str, Any]) -> list[str]:
    workspace = Path(str(sample.get("workspace") or ""))
    copied: list[str] = []
    for relative in (sample.get("case_spec") or {}).get("assets") or []:
        try:
            source = (workspace / relative).resolve()
            source.relative_to(workspace.resolve())
        except (OSError, ValueError):
            continue
        target = folder / "assets" / relative
        if _copy(source, target):
            copied.append(str(target.relative_to(folder)).replace("\\", "/"))
    return copied


def _replay_payload(sample: dict[str, Any], target: Path) -> dict[str, Any]:
    spec = sample.get("case_spec") or {}
    command = 'python -m evals.run_agent_eval --live --replay "{}"'.format(target)
    return {
        "version": 1,
        "case": sample.get("case"),
        "category": sample.get("category"),
        "prompt": spec.get("prompt"),
        "turns": list(spec.get("turns") or []),
        "turn_checks": list(spec.get("turn_checks") or []),
        "export": spec.get("export"),
        "source": spec.get("source") or "",
        "assets": list(spec.get("assets") or []),
        "checks": list(spec.get("checks") or []),
        "clearances": list(spec.get("clearances") or []),
        "repair_attempts": int(spec.get("repair_attempts", 0) or 0),
        "requires_vision": bool(spec.get("requires_vision")),
        "cancel_on_tool": str(spec.get("cancel_on_tool") or ""),
        "recovery_prompt": str(spec.get("recovery_prompt") or ""),
        "model": sample.get("model"),
        "seed": sample.get("seed"),
        "command": command,
    }


def _compact_attempt(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": record.get("index"),
        "kind": record.get("kind"),
        "user_text": record.get("user_text"),
        **_attempt_payload(record),
        "evaluation": record.get("evaluation"),
    }


def compact_sample(sample: dict[str, Any]) -> dict[str, Any]:
    """Summary shape used by ``report.json`` and ``sample.json``."""
    return {
        "case": sample.get("case"),
        "category": sample.get("category"),
        "model": sample.get("model"),
        "seed": sample.get("seed"),
        "first_pass": bool(sample.get("first_pass")),
        "repaired_pass": bool(sample.get("repaired_pass")),
        "passed": bool(sample.get("passed")),
        "skipped": bool(sample.get("skipped")),
        "skip_reason": sample.get("skip_reason") or "",
        "cancel_triggered": bool(sample.get("cancel_triggered")),
        "cancel_recovered": bool(sample.get("cancel_recovered")),
        "forced_cancel": bool(sample.get("forced_cancel")),
        "steps_ok": bool(sample.get("steps_ok", True)),
        "export_check": sample.get("export_check"),
        "repair_attempts": int(sample.get("repair_attempts") or 0),
        "duration_ms": int(sample.get("duration_ms") or 0),
        "final_evaluation": sample.get("final_evaluation") or {},
        "final_model_version": sample.get("final_model_version") or {},
        "artifacts": sample.get("artifact_dir") or "",
        "attempts": [_compact_attempt(item) for item in sample.get("attempts") or []],
    }


def _copy_final(folder: Path, sample: dict[str, Any], last: dict[str, Any]) -> None:
    (folder / "final_script.py").write_text(
        str(sample.get("final_script") or ""), encoding="utf-8"
    )
    evaluation = sample.get("final_evaluation") or {}
    _dump(
        folder / "geometry.json",
        {key: value for key, value in evaluation.items()
         if key not in ("acceptance", "clearances")},
    )
    _dump(folder / "acceptance.json", evaluation.get("acceptance") or {})
    _dump(folder / "clearances.json", evaluation.get("clearances") or [])
    _dump(folder / "model_version.json", sample.get("final_model_version") or {})
    _dump(folder / "export_check.json", sample.get("export_check") or {})
    _dump(folder / "conversation.json", last.get("messages") or [])
    (folder / "events.jsonl").write_text(
        "\n".join(
            json.dumps(item, ensure_ascii=False, default=str)
            for item in last.get("events") or []
        ),
        encoding="utf-8",
    )
    _copy(sample.get("screenshot"), folder / "screenshot.png")


def write_sample(root: str | Path, sample: dict[str, Any]) -> Path:
    """Writes one sample's complete artifact tree before its workspace dies."""
    root = Path(root)
    folder = _unique(
        root
        / "samples"
        / _slug(sample.get("model"))
        / _slug(sample.get("case"))
        / "seed-{}".format(sample.get("seed"))
    )
    folder.mkdir(parents=True, exist_ok=True)
    attempts = sample.get("attempts") or []
    for record in attempts:
        name = "attempt-{}-{}".format(record.get("index"), record.get("kind"))
        _write_attempt(folder / name, record)
    _copy_final(folder, sample, attempts[-1] if attempts else {})
    replay_path = folder / "replay.json"
    payload = _replay_payload(sample, replay_path)
    payload["asset_files"] = _copy_assets(folder, sample)
    _dump(replay_path, payload)
    sample["artifact_dir"] = str(folder)
    _dump(folder / "sample.json", compact_sample(sample))
    return folder


def load_replay(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("replay 文件必须是 JSON 对象")
    if not payload.get("case") or not payload.get("prompt"):
        raise ValueError("replay 文件缺少 case/prompt")
    if not isinstance(payload.get("checks"), list) or not payload["checks"]:
        raise ValueError("replay 文件缺少验收条件")
    return payload


def replay_command(path: str | Path) -> str:
    return 'python -m evals.run_agent_eval --live --replay "{}"'.format(path)


__all__ = [
    "compact_sample",
    "load_replay",
    "replay_command",
    "write_sample",
]