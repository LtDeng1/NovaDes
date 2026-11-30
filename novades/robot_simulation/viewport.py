"""Owned robot presentations in NovaDes's existing OCCT viewport."""

from pathlib import Path
from urllib.parse import unquote

import build123d as bd
from OCP.AIS import AIS_Shaded, AIS_Shape
from OCP.BRep import BRep_Builder
from OCP.gp import gp_Pnt, gp_Trsf
from OCP.Poly import Poly_Triangle
from OCP.RWStl import RWStl
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS_Face

from ..cq_utils import to_compound, to_occ_color
from .urdf import MM_PER_M

COLORS = ("#52acc8", "#e7a55d", "#84a4e4", "#62bc9d", "#da8dab", "#a69cd8")


def _mesh_path(reference: str, roots: tuple[Path, ...]):
    if "://" in reference and not reference.startswith("package://"):
        return None
    package = reference.startswith("package://")
    path = Path(unquote(reference.removeprefix("package://")))
    if path.anchor or ".." in path.parts or path.suffix.lower() != ".stl":
        return None
    prefixes = (path, Path(*path.parts[1:])) if package and len(path.parts) > 1 else (path,)
    for root in roots:
        root = root.resolve()
        for relative in prefixes:
            candidate = (root / relative).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                return candidate
    return None


def _mesh_shape(path: Path, scale):
    triangles = RWStl.ReadFile_s(str(path))
    if triangles is None or triangles.NbTriangles() == 0:
        raise ValueError("STL 没有可显示的三角形。")
    sx, sy, sz = (factor * MM_PER_M for factor in scale)
    if (sx, sy, sz) != (1, 1, 1):
        for index in range(1, triangles.NbNodes() + 1):
            x, y, z = triangles.Node(index).Coord()
            triangles.SetNode(index, gp_Pnt(x * sx, y * sy, z * sz))
        if sx * sy * sz < 0:
            for index in range(1, triangles.NbTriangles() + 1):
                a, b, c = triangles.Triangle(index).Get()
                triangles.SetTriangle(index, Poly_Triangle(a, c, b))
        triangles.UpdateCachedMinMax()
    face = TopoDS_Face()
    BRep_Builder().MakeFace(face, triangles)
    return face


def _primitive(visual):
    size = [value * MM_PER_M for value in visual.dimensions]
    if visual.kind == "box":
        return bd.Box(*size).wrapped
    if visual.kind == "cylinder":
        return bd.Cylinder(*size).wrapped
    return bd.Sphere(*size).wrapped


def _presentation(shape, color):
    obj = AIS_Shape(shape)
    obj.SetColor(to_occ_color(color))
    return obj


class RobotViewport:
    def __init__(self, viewer):
        self.viewer = viewer
        self.visuals = {}
        self.bindings = {}
        self.visible = set()

    def load_visuals(self, robot, roots):
        visuals = {}
        warnings = list(robot.warnings)
        meshes = {}
        marker = None
        for index, (link, geometries) in enumerate(robot.links.items()):
            color = COLORS[index % len(COLORS)]
            visuals[link] = []
            for visual in geometries:
                try:
                    if visual.kind == "mesh":
                        path = _mesh_path(visual.filename, roots)
                        if path is None:
                            warnings.append(f"{link} 的 STL 未找到或不受支持 · {visual.filename}")
                            continue
                        cache_key = (path, visual.dimensions)
                        if cache_key not in meshes:
                            meshes[cache_key] = _mesh_shape(*cache_key)
                        shape = meshes[cache_key]
                    else:
                        shape = _primitive(visual)
                    visuals[link].append((_presentation(shape, color), visual.frame))
                except (OSError, ValueError, RuntimeError) as exc:
                    warnings.append(f"{link} 的显示几何读取失败 · {exc}")
            if not visuals[link]:
                if marker is None:
                    marker = bd.Sphere(2).wrapped
                visuals[link].append((_presentation(marker, color), gp_Trsf()))
        self.visuals = visuals
        return warnings

    def bind(self, link, shape, source_ais, name, frame):
        cad = to_compound(shape)
        if cad.wrapped.IsNull() or cad.wrapped.NbChildren() == 0:
            raise ValueError("所选 CAD 对象没有可显示的几何。")
        obj = _presentation(cad.wrapped, "#f2b76f")
        self.bindings[link] = (obj, frame.Inverted(), source_ais, name)

    def remove_sources(self, removed):
        expired = [link for link, record in self.bindings.items() if record[2] in removed]
        for link in expired:
            self.bindings.pop(link)
        return expired

    def draw(self, frames):
        context = self.viewer._get_context()
        drawn = set()
        for link, frame in frames.items():
            binding = self.bindings.get(link)
            parts = [(binding[0], binding[1])] if binding is not None else self.visuals[link]
            for obj, offset in parts:
                if not context.IsDisplayed(obj):
                    context.Display(obj, int(AIS_Shaded), -1, False)
                self.visible.add(obj)
                context.SetLocation(obj, TopLoc_Location(frame.Multiplied(offset)))
                drawn.add(obj)
        for obj in self.visible - drawn:
            context.Remove(obj, False)
        if drawn or self.visible:
            context.UpdateCurrentViewer()
        self.visible = drawn

    def clear(self):
        context = self.viewer._get_context()
        for obj in self.visible:
            context.Remove(obj, False)
        if self.visible:
            context.UpdateCurrentViewer()
        self.visible.clear()
        self.visuals.clear()
        self.bindings.clear()
