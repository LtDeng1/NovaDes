# -*- coding: utf-8 -*-
"""Measurements for a freshly written STEP deliverable."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable

from .documents import DocumentError, import_document_shape
from .geometry import cancel_requested, is_valid


def measure_export_shape(shape: Any) -> dict[str, Any]:
    box = shape.bounding_box()
    solids = shape.solids()
    return {
        "bbox_size": list(box.size),
        "bbox_min": list(box.min),
        "bbox_max": list(box.max),
        "volume": sum(float(solid.volume) for solid in solids),
        "solid_count": len(solids),
        "valid": is_valid(shape),
    }


def compare_export_metrics(
    live: dict[str, Any],
    imported: dict[str, Any],
    size_tolerance: float = 0.01,
    volume_tolerance: float | None = None,
) -> dict[str, Any]:
    live_size = list(live.get("bbox_size") or [])
    imported_size = list(imported.get("bbox_size") or [])
    size_ok = (
        len(live_size) == len(imported_size) == 3
        and all(
            abs(left - right) <= size_tolerance
            for left, right in zip(live_size, imported_size)
        )
    )
    live_volume = live.get("volume")
    imported_volume = imported.get("volume")
    if volume_tolerance is None:
        volume_tolerance = max(0.01, abs(float(live_volume or 0.0)) * 1e-6)
    volume_ok = (
        live_volume is not None
        and imported_volume is not None
        and abs(live_volume - imported_volume) <= volume_tolerance
    )
    live_solids = live.get("solid_count")
    imported_solids = imported.get("solid_count")
    solid_ok = live_solids is not None and live_solids == imported_solids
    return {
        "ok": size_ok and volume_ok and solid_ok,
        "size_ok": size_ok,
        "volume_ok": volume_ok,
        "solid_ok": solid_ok,
        "live_bbox_size": live_size,
        "imported_bbox_size": imported_size,
        "live_volume": live_volume,
        "imported_volume": imported_volume,
        "live_solid_count": live_solids,
        "imported_solid_count": imported_solids,
        "size_tolerance": size_tolerance,
        "volume_tolerance": volume_tolerance,
    }


def verify_step_readback(path: Path, live: dict[str, Any]) -> dict[str, Any]:
    try:
        shape = import_document_shape(path)
    except DocumentError as exc:
        return {"ok": False, "stage": "reimport", "message": exc.message}
    try:
        imported = measure_export_shape(shape)
    except Exception as exc:  # noqa: BLE001 - kernel could not measure the file
        return {"ok": False, "stage": "measurement", "message": str(exc)}
    comparison = compare_export_metrics(live, imported)
    tolerance = comparison["size_tolerance"]
    placement_ok = all(
        abs(left - right) <= tolerance
        for key in ("bbox_min", "bbox_max")
        for left, right in zip(live[key], imported[key])
    )
    ok = comparison["ok"] and placement_ok and imported["valid"]
    return {
        **comparison,
        "ok": ok,
        "stage": "done" if ok else "comparison",
        "placement_ok": placement_ok,
        "live_bbox_min": live["bbox_min"],
        "live_bbox_max": live["bbox_max"],
        "imported_bbox_min": imported["bbox_min"],
        "imported_bbox_max": imported["bbox_max"],
        "imported_valid": imported["valid"],
    }


def export_cancelled() -> dict[str, Any]:
    return {
        "ok": False,
        "cancelled": True,
        "error": "cancelled",
        "message": "导出已取消。",
    }


def publish_verified_step(
    target: Path, source: Any, write_step: Callable[[Path], Any], cancel: Any = None
) -> dict[str, Any]:
    """Verifies the staged bytes before atomically replacing the deliverable."""
    live = measure_export_shape(source)
    with TemporaryDirectory(prefix=".novades-step-", dir=target.parent) as tmp:
        staged = Path(tmp) / target.name
        write_step(staged)
        if cancel_requested(cancel):
            return export_cancelled()
        if not staged.is_file():
            return {"ok": False, "error": "导出器没有生成文件。", "published": False}
        size = staged.stat().st_size
        readback = verify_step_readback(staged, live)
        if cancel_requested(cancel):
            return export_cancelled()
        if not readback["ok"]:
            return {
                "ok": False,
                "error": "step_readback_failed",
                "message": readback.get("message") or "STEP 回读几何与导出前的模型不一致。",
                "published": False,
                "readback": readback,
            }
        try:
            staged.replace(target)
        except OSError as exc:
            return {
                "ok": False,
                "error": "step_publish_failed",
                "message": "STEP 回读通过，但无法写入交付路径。{}".format(exc),
                "published": False,
                "readback": readback,
            }
    return {"ok": True, "bytes": size, "published": True, "readback": readback}
