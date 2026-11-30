# -*- coding: utf-8 -*-
"""Headless model-corpus evaluation.

Each model runs in the same isolated child process the agent uses, its BREP
objects are imported back, and the manifest's acceptance criteria are evaluated
against measured geometry.  ``--deep`` additionally runs boolean soundness and
topology checks.  The runner never imports Qt.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.cad_process import run_script_process
from cq_editor.agent.exact_geometry import closest_points
from cq_editor.agent.exact_report import check_objects
from cq_editor.agent.geometry import describe_objects


def load_manifest(path: str | Path) -> list[dict[str, Any]]:
    """Reads ``{"models": [...]}`` or a bare list; malformed items are skipped."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    models = payload.get("models") if isinstance(payload, dict) else payload
    if not isinstance(models, list):
        raise ValueError("manifest 必须是数组或含 models 数组的对象")
    return [
        item
        for item in models
        if isinstance(item, dict) and str(item.get("file") or "").strip()
    ]


def model_path(models_dir: str | Path, relative: str) -> Path:
    """Resolves a manifest entry and keeps it inside the corpus directory."""
    root = Path(models_dir).resolve()
    path = (root / str(relative)).resolve()
    path.relative_to(root)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return path


def _error_text(value: Any) -> str:
    if isinstance(value, dict):
        message = str(value.get("message") or value.get("type") or "脚本执行失败")
        line = value.get("line")
        return "第 {} 行：{}".format(line, message) if line else message
    return str(value or "脚本执行失败")


def _measure_clearances(items, checks):
    results = []
    for check in checks:
        left, right = check["objects"]
        shapes = [
            [item["shape"] for item in items if item["name"] == name]
            for name in (left, right)
        ]
        axis = str(check.get("axis") or "").strip().lower()
        direction = str(check.get("direction") or "positive").strip().lower()
        distance = None
        actual = None
        error = ""
        if all(len(matches) == 1 for matches in shapes):
            try:
                closest = closest_points(shapes[0][0], shapes[1][0])
                distance = float(closest.distance)
                actual = distance
                if axis:
                    index = {"x": 0, "y": 1, "z": 2}.get(axis)
                    if index is None:
                        error = "Clearance axis must be x, y or z."
                        actual = None
                    elif direction not in ("positive", "negative"):
                        error = "Clearance direction must be positive or negative."
                        actual = None
                    else:
                        component = "XYZ"[index]
                        actual = (
                            float(getattr(closest.point_b, component))
                            - float(getattr(closest.point_a, component))
                        )
                        if direction == "negative":
                            actual = -actual
            except Exception as exc:
                error = str(exc)
        else:
            error = "Each clearance object name must resolve to exactly one shape."
        target = float(check["value"])
        tolerance = float(check.get("tolerance", 0.01))
        results.append({
            "objects": [left, right], "actual": actual, "distance": distance,
            "axis": axis or None, "direction": direction if axis else None,
            "target": target, "tolerance": tolerance, "error": error,
            "passed": actual is not None and abs(actual - target) <= tolerance,
        })
    return results


def run_model(
    model: dict[str, Any],
    models_dir: str | Path,
    deep: bool = False,
    timeout: float = 300.0,
) -> dict[str, Any]:
    """Runs one corpus model and returns a JSON-ready result."""
    relative = str(model.get("file") or "")
    started = time.perf_counter()
    try:
        path = model_path(models_dir, relative)
        script = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return {
            "file": relative,
            "ok": False,
            "error": "model_path: {}".format(exc),
            "duration_ms": 0,
        }
    outcome = run_script_process(
        script,
        filename=str(path),
        workspace=str(Path(models_dir).resolve()),
        timeout=float(model.get("timeout") or timeout),
    )
    temp_dir = outcome.get("temp_dir")
    try:
        if not outcome.get("ok"):
            return {
                "file": relative,
                "ok": False,
                "error": _error_text(outcome.get("error")),
                "duration_ms": int(
                    (time.perf_counter() - started) * 1000
                ),
            }
        items, import_errors = _import_objects(outcome.get("objects") or [])
        report = describe_objects(items)
        criteria, parse_errors = parse_criteria(model.get("checks") or [])
        if parse_errors:
            return {
                "file": relative,
                "ok": False,
                "error": "invalid_checks: " + "；".join(parse_errors),
                "duration_ms": int(
                    (time.perf_counter() - started) * 1000
                ),
            }
        acceptance = (
            evaluate_acceptance(report, criteria)
            if criteria
            else {"ok": True, "total": 0, "passed": 0, "failed": 0}
        )
        deep_report = (
            check_objects(items, ["sound", "topology"]) if deep else None
        )
        deep_ok = True
        if deep_report is not None:
            deep_ok = not (
                deep_report["summary"]["unsound"]
                or deep_report["summary"]["topology_error_count"]
            )
        clearances = _measure_clearances(items, model.get("clearances") or [])
        ok = (
            bool(items and acceptance.get("ok")) and deep_ok and not import_errors
            and not outcome.get("objects_truncated")
            and all(item["passed"] for item in clearances)
        )
        return {
            "file": relative,
            "ok": ok,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "object_count": report["totals"].get("object_count"),
            "solid_count": report["totals"].get("solid_count"),
            "bbox_size": report["totals"].get("bbox_size"),
            "volume": report["totals"].get("volume"),
            "acceptance": acceptance,
            "clearances": clearances,
            "deep": {
                "ok": deep_ok,
                "summary": deep_report["summary"] if deep_report else None,
            }
            if deep
            else None,
            "import_errors": import_errors,
        }
    finally:
        if temp_dir:
            shutil.rmtree(str(temp_dir), ignore_errors=True)


def _import_objects(
    entries: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    import build123d as bd

    items: list[dict[str, Any]] = []
    errors: list[str] = []
    for entry in entries:
        brep = entry.get("brep")
        if not brep:
            errors.append(
                "{}: {}".format(
                    entry.get("name") or "?",
                    entry.get("error") or "没有 BREP",
                )
            )
            continue
        try:
            shape = bd.import_brep(str(brep))
        except Exception as exc:  # noqa: BLE001 - report per object
            errors.append(
                "{}: import_brep 失败：{}".format(
                    entry.get("name") or "?", exc
                )
            )
            continue
        items.append(
            {
                "name": str(entry.get("name") or "?"),
                "type": "Part",
                "shape": shape,
            }
        )
    return items, errors


def error_text(value: Any) -> str:
    """Public wrapper for human-readable script errors."""
    return _error_text(value)


def import_objects(
    entries: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Public wrapper for the BREP importer used by capability evals."""
    return _import_objects(entries)


def measure_clearances(items, checks):
    """Public wrapper for the independent clearance measurement."""
    return _measure_clearances(items, checks)


__all__ = [
    "error_text",
    "import_objects",
    "load_manifest",
    "measure_clearances",
    "model_path",
    "run_model",
]