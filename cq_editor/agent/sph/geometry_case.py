# -*- coding: utf-8 -*-
"""Prepare a CAD-geometry SPH case directory from model solids.

Selects the fluid solid (and an optional container), fills the fluid with
particles, maps faces to walls (planar + faceted curved, under the solver's
8-wall budget) and writes the deck + config.ini.  Returns the case directory
plus an info dict the report uses.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import numpy as np

from .common import SphError, is_cancelled
from .deck import write_case_dir
from .deck_geometry import generate_geometry_deck
from .deck_solid import generate_solid_deck
from .geometry_study import parse_geometry_study
from .node_sets import node_set_cards, parse_node_sets
from .particles import fill_shape, particle_mass
from .solid_materials import resolve_solid_material
from .stl_source import load_stl_solid
from .wall_mapping import map_walls


def _resolve_stl(path: str, root: Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise SphError("STL 文件必须位于工作区内") from exc
    return candidate


def _select(items: list[dict[str, Any]], part: str) -> list[dict[str, Any]]:
    source = [item for item in items if item.get("shape") is not None]
    needle = str(part or "").strip()
    if not needle:
        return source
    exact = [item for item in source if str(item.get("name") or "") == needle]
    if len(exact) == 1:
        return exact
    lowered = needle.casefold()
    matched = [
        item for item in source
        if lowered in str(item.get("name") or "").casefold()
    ]
    if not matched:
        raise SphError(
            "模型树中没有匹配的零件：{}；可用：{}".format(
                needle, ", ".join(str(i.get("name")) for i in source) or "(空)"
            )
        )
    return matched


def _combined_shape(selected: list[dict[str, Any]]):
    if len(selected) == 1:
        return selected[0]["shape"]
    from build123d import Compound

    return Compound([item["shape"] for item in selected])


def _free_wall_info(mpi_dropped: bool = False, stl_dropped: bool = False) -> dict:
    """Wall-info for a deck with no rigid walls (free fluid / solid body)."""
    return {
        "wall_count": 0, "walls": [], "faceted": {},
        "skipped_curved": [], "unsupported_surfaces": [],
        "wall_budget": 0, "wall_truncated": False,
        "mpi_walls_dropped": mpi_dropped, "stl_walls_dropped": stl_dropped,
    }


def prepare_geometry_case(
    items: list[dict[str, Any]],
    options: dict[str, Any],
    root: Path,
    cancel: Any = None,
) -> tuple[Path, str, list[Any], dict[str, Any]]:
    from ..fea.faces import FaceTable
    from ..fea.study_io import study_value

    study = parse_geometry_study(study_value(options.get("study"), root))
    backend = str(options.get("backend") or "cpu").strip().lower()
    mpi = backend == "mpi"
    stl_path = str(study.stl or "").strip()
    if stl_path:
        solid = load_stl_solid(_resolve_stl(stl_path, root))
        selected = [{"name": Path(stl_path).stem, "shape": solid}]
    else:
        selected = _select(list(items), study.part)
        if not selected:
            raise SphError("模型树中没有可用于 SPH 的实体；请先成功运行脚本")
    points = fill_shape(
        _combined_shape(selected), study.spacing_m, unit_scale=study.unit_scale,
        shrink=study.shrink, cancel=cancel,
    )
    if is_cancelled(cancel):
        raise SphError("粒子生成已取消")
    boundary_lines, ns_info = node_set_cards(points, parse_node_sets(study.node_sets))
    # MPI streaming input rejects %node_set / %boundary_* / %fixed_particle
    # (DataIn_Dispatch.f90): prescribed boundaries are serial-only.  Drop them
    # for MPI (fluid or solid) and flag it, mirroring the MPI wall drop.
    mpi_boundaries_dropped = bool(mpi and boundary_lines)
    if mpi_boundaries_dropped:
        boundary_lines = []
        ns_info = {"node_set_count": 0, "constrained_particles": 0, "node_sets": []}
    solid_resolved = (
        resolve_solid_material(study.solid, study.solid_overrides)
        if study.solid else None
    )
    if solid_resolved is not None:
        # A strength-model solid is a free body constrained by %node_set /
        # %boundary_* (e.g. a fixed anvil), never by rigid walls.
        wall_info = _free_wall_info()
        deck = generate_solid_deck(study, points, solid_resolved, boundary_lines)
    else:
        # MPI rejects rigid walls; an STL source has triangulated faces that
        # cannot map to the solver's planar 8-wall budget.  Both free-fluid.
        free_fluid = mpi or bool(stl_path)
        if free_fluid:
            wall_lines: list[str] = []
            wall_info = _free_wall_info(
                mpi_dropped=bool(mpi and (study.walls != "none" or study.container)),
                stl_dropped=bool(stl_path and study.walls != "none"),
            )
        else:
            centroid = points.mean(axis=0)
            fluid_faces = FaceTable(selected)
            container_faces = None
            if study.container:
                container_faces = FaceTable(_select(list(items), study.container))
            wall_lines, wall_info = map_walls(
                fluid_faces, container_faces, study, centroid, study.unit_scale
            )
        deck = generate_geometry_deck(
            study, points, wall_lines, mpi_compatible=mpi, boundary_lines=boundary_lines
        )
    case_dir = root / "tmp" / "sph-geom-{}".format(uuid.uuid4().hex[:8])
    write_case_dir(case_dir, deck)
    info = {
        "case_kind": "geometry",
        "part": str(selected[0].get("name") or ""),
        "objects": [str(item.get("name") or "") for item in selected],
        "container": study.container or None,
        "material": study.material,
        "dimension": study.dimension,
        "spacing_m": study.spacing_m,
        "particle_count": int(len(points)),
        "particle_mass": particle_mass(study.rho, study.spacing_m, study.dimension),
        "rho": study.rho,
        "gravity": list(study.gravity),
        "stl_source": bool(stl_path),
        "solid": solid_resolved["name"] if solid_resolved else None,
        "solid_model": solid_resolved["model"] if solid_resolved else None,
        "mpi_boundaries_dropped": mpi_boundaries_dropped,
        **wall_info,
        **ns_info,
    }
    return case_dir, "case", study.checks, info


__all__ = ["prepare_geometry_case"]