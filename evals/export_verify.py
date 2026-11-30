# -*- coding: utf-8 -*-
"""Independent verification of an exported model file.

The export must be bound to the current script revision, must exist on disk,
and must re-import to the same bounding box/volume as the live BREP.  Criteria
in ``export.checks`` are evaluated on the re-imported geometry, so a stale or
wrong-version export cannot pass by pointing at the agent's own claim.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.documents import DocumentError, import_document_shape
from cq_editor.agent.export_readback import compare_export_metrics
from cq_editor.agent.geometry import describe_objects

_SUFFIX = {"step": ".step", "stp": ".step", "brep": ".brep"}


def verify_export(
    host: Any,
    spec: dict[str, Any],
    fallback_checks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Exports, re-imports and independently measures one shipped file."""
    fmt = str(spec.get("format") or "step").strip().lower()
    suffix = _SUFFIX.get(fmt)
    if suffix is None:
        return {"ok": False, "stage": "format", "error": "不支持的导出复测格式：{}".format(fmt)}
    path = str(spec.get("path") or ("export" + suffix))
    exported = host.export_model(fmt, path)
    if not exported.get("ok"):
        return {"ok": False, "stage": "export", "export": exported}
    target = Path(str(exported.get("absolute_path") or ""))
    if not target.is_file():
        target = Path(str(host.workspace)) / path
    if not target.is_file():
        return {
            "ok": False,
            "stage": "file_missing",
            "export": exported,
            "error": "导出器没有生成文件：{}".format(target),
        }
    try:
        shape = import_document_shape(target)
    except DocumentError as exc:
        return {
            "ok": False,
            "stage": "reimport",
            "export": exported,
            "error": exc.message,
        }
    items = [{"name": "exported", "shape": shape}]
    imported = describe_objects(items)
    live = describe_objects(list(host.items))
    checks = list(spec.get("checks") or fallback_checks or [])
    criteria, parse_errors = parse_criteria(checks)
    acceptance = (
        evaluate_acceptance(imported, criteria)
        if criteria and not parse_errors
        else {"ok": True, "total": 0, "passed": 0, "failed": 0, "criteria": []}
    )
    volume_tolerance = spec.get("volume_tolerance")
    comparison = compare_export_metrics(
        live["totals"],
        imported["totals"],
        size_tolerance=float(spec.get("size_tolerance", 0.01)),
        volume_tolerance=None if volume_tolerance is None else float(volume_tolerance),
    )
    ok = (
        not parse_errors
        and bool(acceptance.get("ok"))
        and bool(comparison["ok"])
        and exported.get("model_version") is not None
    )
    return {
        "ok": ok,
        "stage": "done" if ok else "measurement",
        "format": fmt,
        "path": path,
        "absolute_path": str(target),
        "bytes": target.stat().st_size,
        "export": exported,
        "reimport": {
            "bbox_size": imported["totals"].get("bbox_size"),
            "volume": imported["totals"].get("volume"),
            "solid_count": imported["totals"].get("solid_count"),
            "truncated": bool(imported.get("truncated")),
        },
        "compare": comparison,
        "acceptance": acceptance,
        "parse_errors": parse_errors,
    }


__all__ = ["verify_export"]
