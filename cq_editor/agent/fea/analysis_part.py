# -*- coding: utf-8 -*-
"""Full-part linear-static FEA: netgen C3D10, CalculiX, checks."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Iterable

from .assembly_mesh import check_connected, tie_blocks
from .c3d10 import c3d10_elements
from .calculix import FeaError, find_solver, run_deck
from .datfile import read_dat
from .deck import write_deck
from .faces import FaceTable
from .loads import nodal_forces
from .netgen_mesh import INSTALL_HINT, MeshError, netgen_available
from .part_mesh import density_of_element, mesh_stats, mesh_study
from .post import build_outcome
from .study import parse_study
from .study_io import study_value
from .supports import check_held, supports_of

NOTES = [
    "完整零件线性静态分析：二次四面体 C3D10、各向同性线弹性、小变形。",
    "结果是首轮工程校核，不是认证；尖角、固定边和绑定边可能出现随网格细化的应力奇异。",
    "不支持非线性接触、滑动、螺栓预紧、塑性、屈曲、疲劳、热和动力学。",
]


def _cancelled(cancel: Any) -> bool:
    return bool(getattr(cancel, "is_set", lambda: False)())


def _cancel_result() -> dict[str, Any]:
    return {
        "ok": False,
        "cancelled": True,
        "error": "cancelled",
        "message": "FEA 已取消。",
    }


def _select(items: Iterable[dict[str, Any]], part: str) -> list[dict[str, Any]]:
    source = [item for item in items if item.get("shape") is not None]
    needle = str(part or "").strip()
    if not needle:
        return source
    exact = [item for item in source if str(item.get("name") or "") == needle]
    if len(exact) == 1:
        return exact
    lowered = needle.casefold()
    return [
        item
        for item in source
        if lowered in str(item.get("name") or "").casefold()
    ]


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


def _failure(error: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": error, "message": message, **extra}


def _not_available(**extra: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "available": False,
        "status": "not_available",
        "checked": False,
        "notes": NOTES,
        **extra,
    }


def analyze_part(
    items: Iterable[dict[str, Any]],
    options: dict[str, Any],
    workspace_root: str | Path,
    cancel: Any = None,
) -> dict[str, Any]:
    """Meshes real parts, solves a study, and reports checks and findings."""
    if _cancelled(cancel):
        return _cancel_result()
    selected = _select(items, str(options.get("part") or ""))
    if not selected:
        return _failure(
            "part_not_found",
            "模型树中没有匹配的零件：{}".format(options.get("part") or "(空)"),
        )
    root = Path(workspace_root or ".").resolve()
    try:
        study = parse_study(study_value(options.get("study"), root))
    except (TypeError, ValueError) as exc:
        return _failure("invalid_study", str(exc))
    if not netgen_available():
        return _not_available(install_hint=INSTALL_HINT)
    timeout = float(options.get("timeout") or 900.0)
    try:
        faces = FaceTable(selected)
        volume, materials = mesh_study(selected, study, faces, timeout)
        if len(selected) > 1:
            check_connected(volume, study.fixtures, study.connections, faces)
        supports = supports_of(volume, study.fixtures, faces)
        check_held(volume, supports)
        density = density_of_element(volume.part_of, materials)
        forces = nodal_forces(volume, study.loads, faces, density)
    except (MeshError, ValueError, AttributeError) as exc:
        return _failure("mesh_failed", str(exc))
    if _cancelled(cancel):
        return _cancel_result()
    deck_path = root / "tmp" / "fea-part-{}-{}.inp".format(
        _slug(str(selected[0].get("name") or "part")), uuid.uuid4().hex[:8]
    )
    try:
        elements = c3d10_elements(volume.nodes, volume.tets)
        surfaces, ties = (
            tie_blocks(
                volume,
                study.connections,
                faces,
                study.contact_tolerance_mm,
            )
            if len(selected) > 1
            else ((), ())
        )
        write_deck(
            deck_path,
            volume.nodes,
            elements,
            volume.part_of,
            materials,
            supports.held,
            supports.frames,
            forces,
            surfaces=surfaces,
            ties=ties,
        )
    except (ValueError, OSError) as exc:
        return _failure("deck_failed", str(exc))
    deck_relative = _relative(deck_path, root)
    mesh = mesh_stats(volume, study)
    solver = find_solver(
        str(options.get("solver") or ""),
        options.get("plugin_solvers") or (),
    )
    if not solver:
        return _not_available(
            mode="part",
            deck=deck_relative,
            mesh=mesh,
            material=[material.as_dict() for material in materials],
            study=study.as_dict(),
            install_hint="在 WSL 中安装 CalculiX（ccx），并用「导入本地求解器」导入后重试。",
        )
    try:
        result = run_deck(
            solver,
            deck_path,
            cwd=deck_path.parent,
            timeout=timeout,
            cancel=cancel,
        )
    except FeaError as exc:
        if _cancelled(cancel):
            return _cancel_result()
        return _failure("fea_failed", str(exc), deck=deck_relative)
    if not result.get("ok"):
        return {
            "ok": False,
            "error": "solver_failed",
            "available": True,
            "status": "failed",
            "message": (
                "CalculiX 求解失败（返回码 {}）；请检查 solver 输出或网格质量。"
            ).format(result.get("returncode")),
            "deck": deck_relative,
            "mesh": mesh,
            "returncode": result.get("returncode"),
            "stdout_tail": result.get("stdout_tail"),
            "stderr_tail": result.get("stderr_tail"),
        }
    try:
        data = read_dat(deck_path.with_suffix(".dat"))
        outcome = build_outcome(
            volume,
            elements,
            data,
            forces,
            supports,
            volume.part_of,
            materials,
            study.checks,
            study.margin,
            result.get("solver") or str(solver),
        )
    except (ValueError, KeyError, IndexError) as exc:
        return _failure("result_failed", str(exc), deck=deck_relative)
    summary = outcome.summary
    failed = any(
        finding.get("severity") == "error" for finding in summary["findings"]
    ) or any(check.get("status") == "fails" for check in summary["checks"])
    return {
        "ok": True,
        "available": True,
        "status": "failed" if failed else "passed",
        "checked": True,
        "mode": "part",
        "solver": str(solver),
        "deck": deck_relative,
        "mesh": mesh,
        "material": [material.as_dict() for material in materials],
        "study": study.as_dict(),
        **summary,
        "notes": NOTES,
    }


__all__ = ["NOTES", "analyze_part"]
