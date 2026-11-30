# -*- coding: utf-8 -*-
"""Deep geometry checks over the model tree's snapshotted shapes.

The cheap metrics live in :mod:`geometry`; these checks are the expensive
ones (boolean soundness, topology status, self-intersections, free edges and
pairwise interference).  Every check is best-effort: one kernel failure is
reported for that object without aborting the rest.
"""
from __future__ import annotations

from typing import Any, Iterable

from .exact_geometry import (
    free_edges,
    is_sound,
    overlap_volume,
    self_intersections,
    topology_errors,
)
from .geometry import cancel_requested

MAX_OBJECTS = 50
MAX_PAIRS = 200
CHECK_NAMES = (
    "sound",
    "topology",
    "self_intersections",
    "boundary_edges",
)


def check_objects(
    items: Iterable[dict[str, Any]],
    checks: Iterable[str] = ("sound", "topology"),
    cancel: Any = None,
) -> dict[str, Any]:
    """Runs the requested checks and returns findings, never a pass/fail claim."""
    requested = [
        name for name in checks if name in CHECK_NAMES or name == "overlap"
    ]
    source = list(items)
    objects: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for item in source[:MAX_OBJECTS]:
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
                "message": "几何检查已取消。",
                "objects": objects,
            }
        shape = item.get("shape")
        if shape is None:
            continue
        name = str(item.get("name") or "?")
        entry: dict[str, Any] = {
            "name": name,
            "type": str(item.get("type") or "Shape"),
        }
        for check in requested:
            if check == "overlap":
                continue
            try:
                entry.update(_run_check(check, shape))
            except Exception as exc:  # noqa: BLE001 - one check must not abort
                entry.setdefault("errors", {})[check] = str(exc)
                errors.append(
                    {"object": name, "check": check, "error": str(exc)}
                )
        objects.append(entry)

    overlaps: list[dict[str, Any]] = []
    pairs_checked = 0
    shapes = [
        (str(item.get("name") or "?"), item.get("shape"))
        for item in source[:MAX_OBJECTS]
        if item.get("shape") is not None
    ]
    if "overlap" in requested:
        for left in range(len(shapes)):
            for right in range(left + 1, len(shapes)):
                if pairs_checked >= MAX_PAIRS:
                    break
                if cancel_requested(cancel):
                    return {
                        "ok": False,
                        "cancelled": True,
                        "error": "cancelled",
                        "message": "干涉检查已取消。",
                        "objects": objects,
                        "overlaps": overlaps,
                    }
                pairs_checked += 1
                try:
                    volume = overlap_volume(
                        shapes[left][1], shapes[right][1]
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(
                        {
                            "object": "{} / {}".format(
                                shapes[left][0], shapes[right][0]
                            ),
                            "check": "overlap",
                            "error": str(exc),
                        }
                    )
                    continue
                if volume > 1e-6:
                    overlaps.append(
                        {
                            "a": shapes[left][0],
                            "b": shapes[right][0],
                            "volume": round(float(volume), 6),
                        }
                    )

    summary = _summary(objects, overlaps)
    return {
        "ok": True,
        "checks": requested,
        "objects": objects,
        "overlaps": overlaps,
        "pairs_checked": pairs_checked,
        "pairs_truncated": pairs_checked >= MAX_PAIRS,
        "errors": errors,
        "summary": summary,
        "has_findings": bool(
            summary["unsound"]
            or summary["topology_error_count"]
            or summary["self_intersection_count"]
            or summary["free_edge_count"]
            or overlaps
            or errors
        ),
        "truncated": len(source) > MAX_OBJECTS,
    }


def _run_check(check: str, shape: Any) -> dict[str, Any]:
    if check == "sound":
        return {"sound": bool(is_sound(shape))}
    if check == "topology":
        issues = topology_errors(shape)
        return {
            "topology_errors": [issue.as_dict() for issue in issues],
            "topology_error_count": len(issues),
        }
    if check == "self_intersections":
        issues = self_intersections(shape)
        return {
            "self_intersections": [issue.as_dict() for issue in issues],
            "self_intersection_count": len(issues),
        }
    edges = free_edges(shape)
    return {"free_edge_count": len(edges)}


def _summary(
    objects: list[dict[str, Any]], overlaps: list[dict[str, Any]]
) -> dict[str, Any]:
    unsound = [
        entry["name"] for entry in objects if entry.get("sound") is False
    ]
    topology_count = sum(
        int(entry.get("topology_error_count") or 0) for entry in objects
    )
    self_count = sum(
        int(entry.get("self_intersection_count") or 0) for entry in objects
    )
    free_count = sum(
        int(entry.get("free_edge_count") or 0) for entry in objects
    )
    largest = max(
        (float(item.get("volume") or 0.0) for item in overlaps), default=0.0
    )
    return {
        "object_count": len(objects),
        "unsound": unsound,
        "topology_error_count": topology_count,
        "self_intersection_count": self_count,
        "free_edge_count": free_count,
        "overlap_count": len(overlaps),
        "max_overlap_volume": round(largest, 6),
    }


__all__ = ["CHECK_NAMES", "check_objects"]