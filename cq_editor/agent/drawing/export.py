# -*- coding: utf-8 -*-
"""Service-side drawing export over an ``export_input`` shape snapshot."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..model_version import reference_version_error
from .render import render_drawing_pdf
from .types import DrawingError


def _cancelled(cancel: Any) -> bool:
    return bool(getattr(cancel, "is_set", lambda: False)())


def _relative(target: Path, root: Path) -> str:
    try:
        return target.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(target)


def export_prepared_drawing(
    prepared: dict[str, Any],
    options: dict[str, Any],
    cancel: Any = None,
) -> dict[str, Any]:
    """Renders a PDF from a host export snapshot; returns a JSON-ready result."""
    mismatch = reference_version_error(
        prepared.get("model_version"), options.get("expected_model_revision", "")
    )
    if mismatch:
        return mismatch
    if _cancelled(cancel):
        return {
            "ok": False,
            "cancelled": True,
            "error": "cancelled",
            "message": "工程图导出已取消。",
        }
    target = Path(str(prepared.get("target") or ""))
    root = Path(str(prepared.get("root") or ""))
    try:
        report = render_drawing_pdf(
            target,
            prepared.get("shapes") or [],
            views=options.get("views") or ("front", "top", "right", "iso"),
            paper=str(options.get("paper") or "a4"),
            scale=float(options.get("scale") or 0.0),
            title=str(options.get("title") or "NOVADES DRAWING"),
            include_hidden=bool(options.get("include_hidden")),
            include_dimensions=bool(options.get("include_dimensions", True)),
            options=options,
        )
    except DrawingError as exc:
        return {"ok": False, "error": "drawing_failed", "message": str(exc)}
    except Exception as exc:  # noqa: BLE001 - report renderer failures
        return {"ok": False, "error": "drawing_failed", "message": str(exc)}
    if _cancelled(cancel):
        return {
            "ok": False,
            "cancelled": True,
            "error": "cancelled",
            "message": "工程图导出已取消。",
        }
    report.update(
        {
            "ok": True,
            "format": "pdf",
            "path": _relative(target, root) if str(root) else str(target),
            "absolute_path": str(target.resolve()),
            "object_count": len(prepared.get("shapes") or []),
            "model_version": prepared.get("model_version"),
        }
    )
    return report


__all__ = ["export_prepared_drawing"]