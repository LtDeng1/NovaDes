# -*- coding: utf-8 -*-
"""Equivalent-beam analysis pipeline shared by the FEA tool and service."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Iterable

from .beam import DIRECTIONS, generate_cantilever_deck
from .calculix import FeaError, find_solver, run_deck

INSTALL_HINT = (
    "在 WSL 中安装 CalculiX（ccx），并用「导入本地求解器」导入它。"
    "可用 NOVADES_CCX 设置可执行文件，用 NOVADES_CCX_WSL_DISTRO 指定发行版。"
)
NOTES = [
    "这是按零件包围盒生成的等效悬臂梁 C3D8 网格，不是完整零件网格。",
    "结果只适合比较载荷/尺寸趋势，不能替代真实约束、接触和应力集中分析。",
]


def _cancelled(cancel: Any) -> bool:
    return bool(getattr(cancel, "is_set", lambda: False)())


def _cancelled_result() -> dict[str, Any]:
    return {
        "ok": False,
        "cancelled": True,
        "error": "cancelled",
        "message": "FEA 已取消。",
    }


def _select(
    items: Iterable[dict[str, Any]], part: str
) -> dict[str, Any] | None:
    source = [item for item in items if item.get("shape") is not None]
    if not source:
        return None
    needle = str(part or "").strip()
    if not needle:
        return source[0]
    for item in source:
        if str(item.get("name") or "") == needle:
            return item
    lowered = needle.casefold()
    for item in source:
        if lowered in str(item.get("name") or "").casefold():
            return item
    return None


def _dimensions(
    item: dict[str, Any], options: dict[str, Any]
) -> tuple[float, float, float]:
    box = item["shape"].bounding_box()
    size = getattr(box, "size", None)
    auto = (
        float(getattr(size, "X", 0.0) or 0.0),
        float(getattr(size, "Y", 0.0) or 0.0),
        float(getattr(size, "Z", 0.0) or 0.0),
    )
    values = []
    for key, fallback in zip(("length", "width", "height"), auto):
        value = options.get(key)
        values.append(float(value) if value not in (None, "") else fallback)
    return values[0], values[1], values[2]


def _slug(value: str) -> str:
    text = "".join(
        ch for ch in str(value or "part").lower() if ch.isalnum() or ch in "-_"
    )
    return text[:40] or "part"


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def analyze_fea(
    items: Iterable[dict[str, Any]],
    options: dict[str, Any],
    workspace_root: str | Path,
    cancel: Any = None,
) -> dict[str, Any]:
    """Dispatches the legacy beam check or the full-part study."""
    mode = str(options.get("mode") or "beam").strip().lower()
    if mode in ("part", "full", "assembly"):
        from .analysis_part import analyze_part

        return analyze_part(items, options, workspace_root, cancel)
    if mode not in ("beam", "cantilever"):
        return {
            "ok": False,
            "error": "invalid_mode",
            "message": "mode 必须是 beam 或 part",
        }
    return analyze_cantilever(items, options, workspace_root, cancel)


def analyze_cantilever(
    items: Iterable[dict[str, Any]],
    options: dict[str, Any],
    workspace_root: str | Path,
    cancel: Any = None,
) -> dict[str, Any]:
    """Meshes the selected object's envelope and runs CalculiX if available."""
    if _cancelled(cancel):
        return _cancelled_result()
    item = _select(items, str(options.get("part") or ""))
    if item is None:
        return {
            "ok": False,
            "error": "part_not_found",
            "message": "模型树中没有匹配的零件：{}".format(
                options.get("part") or "(空)"
            ),
        }
    try:
        length, width, height = _dimensions(item, options)
    except (AttributeError, TypeError, ValueError):
        return {
            "ok": False,
            "error": "invalid_geometry",
            "message": "无法从对象包围盒取得梁尺寸，请显式给出 length/width/height。",
        }
    direction = str(options.get("direction") or "z").lower()
    if direction not in DIRECTIONS:
        return {"ok": False, "error": "invalid_direction"}
    root = Path(workspace_root or ".").resolve()
    tmp = root / "tmp"
    deck_path = tmp / "fea-{}-{}.inp".format(
        _slug(str(item.get("name") or "part")), uuid.uuid4().hex[:8]
    )
    try:
        mesh = generate_cantilever_deck(
            deck_path,
            length,
            width,
            height,
            youngs_mpa=options.get("youngs_mpa") or 210_000.0,
            poisson=options.get("poisson", 0.3),
            load_n=options.get("load_n") or 100.0,
            direction=direction,
            nx=int(options.get("nx") or 20),
            ny=int(options.get("ny") or 4),
            nz=int(options.get("nz") or 4),
            material=str(options.get("material") or "STEEL"),
        )
    except (FeaError, TypeError, ValueError) as exc:
        return {"ok": False, "error": "invalid_request", "message": str(exc)}
    if _cancelled(cancel):
        return _cancelled_result()
    deck_relative = _relative(deck_path, root)
    solver = find_solver(
        str(options.get("solver") or ""),
        options.get("plugin_solvers") or (),
    )
    if not solver:
        return {
            "ok": True,
            "available": False,
            "status": "not_available",
            "checked": False,
            "deck": deck_relative,
            "mesh": mesh,
            "install_hint": INSTALL_HINT,
            "notes": NOTES,
        }
    try:
        result = run_deck(
            solver,
            deck_path,
            cwd=tmp,
            timeout=float(options.get("timeout") or 300.0),
            cancel=cancel,
        )
    except FeaError as exc:
        if _cancelled(cancel):
            return _cancelled_result()
        return {
            "ok": False,
            "error": "fea_failed",
            "message": str(exc),
            "deck": deck_relative,
        }
    if not result.get("ok"):
        return {
            "ok": False,
            "error": "solver_failed",
            "available": True,
            "status": "failed",
            "deck": deck_relative,
            "mesh": mesh,
            "returncode": result.get("returncode"),
            "stdout_tail": result.get("stdout_tail"),
            "stderr_tail": result.get("stderr_tail"),
            "max_displacement_mm": result.get("max_displacement_mm"),
            "max_von_mises_mpa": result.get("max_von_mises_mpa"),
        }
    stress = result.get("max_von_mises_mpa")
    yield_mpa = float(options.get("yield_mpa") or 235.0)
    safety = None
    if stress and yield_mpa > 0:
        safety = round(yield_mpa / float(stress), 4)
    return {
        "ok": True,
        "available": True,
        "status": "passed" if safety is None or safety >= 1.0 else "failed",
        "checked": True,
        "solver": str(solver),
        "deck": deck_relative,
        "mesh": mesh,
        "max_displacement_mm": result.get("max_displacement_mm"),
        "max_von_mises_mpa": stress,
        "yield_mpa": yield_mpa,
        "safety_factor": safety,
        "node_count": result.get("node_count"),
        "stress_samples": result.get("stress_samples"),
        "notes": NOTES,
    }


__all__ = ["INSTALL_HINT", "NOTES", "analyze_cantilever", "analyze_fea"]
