# -*- coding: utf-8 -*-
"""External STL mesh -> closed BRep solid for SPH particle filling.

The solver has no STL card; particle filling needs a closed solid for
``BRepClass3d_SolidClassifier``.  An STL is a triangulated shell, so this
reads the triangles (``StlAPI_Reader``), sews them into a shell
(``BRepBuilderAPI_Sewing``) and builds a solid (``BRepBuilderAPI_MakeSolid``).
The mesh must be watertight; a non-closed or invalid solid is refused with a
clear message rather than silently producing wrong particles.  STL native
units are preserved (model millimetres by default); ``fill_shape`` applies
the study ``unit_scale``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .common import SphError


def _shells(sewed: Any) -> list[Any]:
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer

    if sewed.ShapeType() == TopAbs_SHELL:
        return [sewed]
    found = []
    explorer = TopExp_Explorer(sewed, TopAbs_SHELL)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def load_stl_solid(path: str | Path, *, tolerance: float = 1e-3) -> Any:
    """Returns a build123d Solid/Compound sewn from a watertight STL file."""
    import build123d as bd
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.StlAPI import StlAPI_Reader
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS, TopoDS_Shape

    target = Path(path)
    if not target.is_file():
        raise SphError("STL 文件不存在：{}".format(path))
    shape = TopoDS_Shape()
    if not StlAPI_Reader().Read(shape, str(target)) or shape.IsNull():
        raise SphError("STL 读取失败（不是有效 STL 网格）：{}".format(target.name))
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    if not faces.More():
        raise SphError("STL 不含三角面：{}".format(target.name))
    sewing = BRepBuilderAPI_Sewing(float(tolerance))
    sewing.Add(shape)
    sewing.Perform()
    shells = _shells(sewing.SewedShape())
    if not shells:
        raise SphError(
            "STL 未缝合出封闭壳（网格可能不水密）；请修复网格后重试：{}".format(target.name)
        )
    solids = []
    for shell in shells:
        solid = BRepBuilderAPI_MakeSolid(TopoDS.Shell(shell)).Solid()
        if not BRepCheck_Analyzer(solid).IsValid():
            raise SphError(
                "STL 缝合实体无效（自交/破面）；请修复网格：{}".format(target.name)
            )
        solids.append(bd.Solid(solid))
    return solids[0] if len(solids) == 1 else bd.Compound(solids)


__all__ = ["load_stl_solid"]