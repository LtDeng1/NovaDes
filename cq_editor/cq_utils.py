import sys
from importlib import reload
from types import SimpleNamespace
from typing import List, Union

import build123d as bd

try:
    import cadquery as cq
except ImportError:
    cq = None

from OCP.XCAFPrs import XCAFPrs_AISObject
from OCP.TopoDS import TopoDS_Shape
from OCP.AIS import AIS_InteractiveObject, AIS_Shape
from OCP.Quantity import (
    Quantity_TOC_RGB as TOC_RGB,
    Quantity_Color,
    Quantity_NOC_GOLD as GOLD,
)
from OCP.Graphic3d import Graphic3d_NOM_JADE, Graphic3d_MaterialAspect
from OCP.Prs3d import Prs3d_LineAspect
from OCP.Aspect import Aspect_TOL_SOLID

from PySide6.QtGui import QColor

from .cq_export import export

DEFAULT_FACE_COLOR = Quantity_Color(GOLD)
DEFAULT_MATERIAL = Graphic3d_MaterialAspect(Graphic3d_NOM_JADE)


def is_cq_obj(obj):
    if isinstance(obj, (bd.Shape, bd.Builder, TopoDS_Shape, AIS_InteractiveObject)):
        return True
    if isinstance(obj, (list, tuple)) and obj and all(isinstance(x, (bd.Shape, bd.Builder, TopoDS_Shape)) for x in obj):
        return True
    if cq is not None:
        try:
            from cadquery import Workplane, Shape, Assembly, Sketch
            if isinstance(obj, (Workplane, Shape, Assembly, Sketch)):
                return True
        except Exception:
            pass
    return False

is_bd_obj = is_cq_obj


def find_cq_objects(results: dict):
    return {
        k: SimpleNamespace(shape=v, options={})
        for k, v in results.items()
        if is_cq_obj(v)
    }

find_bd_objects = find_cq_objects


def to_compound(
    obj: Union[bd.Shape, bd.Builder, List[bd.Shape], TopoDS_Shape],
):
    if isinstance(obj, bd.Builder):
        out = obj._output_obj() or getattr(obj, "part", None) or getattr(obj, "sketch", None) or getattr(obj, "line", None)
        return to_compound(out) if out is not None else bd.Compound([])
    elif isinstance(obj, bd.Compound):
        return obj
    elif isinstance(obj, bd.Shape):
        return bd.Compound([obj])
    elif isinstance(obj, TopoDS_Shape):
        return bd.Compound([bd.Shape.cast(obj)])
    elif isinstance(obj, (list, tuple)):
        if not obj:
            return bd.Compound([])
        shapes = []
        for o in obj:
            if isinstance(o, bd.Builder):
                s = o._output_obj() or getattr(o, "part", None) or getattr(o, "sketch", None) or getattr(o, "line", None)
                if s is not None:
                    shapes.append(s)
            elif isinstance(o, bd.Shape):
                shapes.append(o)
            elif isinstance(o, TopoDS_Shape):
                shapes.append(bd.Shape.cast(o))
            elif cq is not None:
                try:
                    if isinstance(o, cq.Workplane):
                        shapes.extend(bd.Shape.cast(v.wrapped) for v in o.vals())
                    elif isinstance(o, cq.Shape):
                        shapes.append(bd.Shape.cast(o.wrapped))
                except Exception:
                    pass
        return bd.Compound(shapes)
    elif cq is not None:
        try:
            if isinstance(obj, cq.Workplane):
                vals = [bd.Shape.cast(v.wrapped) for v in obj.vals()]
                return bd.Compound(vals)
            elif isinstance(obj, cq.Shape):
                return bd.Compound([bd.Shape.cast(obj.wrapped)])
            elif isinstance(obj, cq.Sketch):
                vals = [bd.Shape.cast(f.wrapped) for f in obj]
                return bd.Compound(vals)
        except Exception:
            pass

    raise ValueError(f"Invalid type {type(obj)}")


def to_workplane(obj: bd.Shape):
    if cq is not None:
        try:
            rv = cq.Workplane("XY")
            rv.objects = [obj]
            return rv
        except Exception:
            pass
    return obj


def make_AIS(
    obj: Union[
        bd.Shape,
        bd.Builder,
        List[bd.Shape],
        AIS_InteractiveObject,
    ],
    options={},
):
    shape = None

    if isinstance(obj, AIS_InteractiveObject):
        ais = obj
    elif isinstance(obj, bd.Builder):
        out = obj._output_obj() or getattr(obj, "part", None) or getattr(obj, "sketch", None) or getattr(obj, "line", None)
        return make_AIS(out, options)
    elif hasattr(obj, "children") and obj.children:
        from build123d.exporters3d import _create_xde
        doc = _create_xde(obj)
        ais = XCAFPrs_AISObject(doc.Main())
        shape = obj
    elif cq is not None and isinstance(obj, getattr(cq, "Assembly", ())):
        try:
            from cadquery.occ_impl.assembly import toCAF
            label, shape = toCAF(obj)
            ais = XCAFPrs_AISObject(label)
        except Exception:
            shape = to_compound(obj)
            ais = AIS_Shape(shape.wrapped)
    else:
        shape = to_compound(obj)
        ais = AIS_Shape(shape.wrapped)

    set_material(ais, DEFAULT_MATERIAL)
    set_color(ais, DEFAULT_FACE_COLOR)

    if hasattr(shape, "color") and shape.color is not None:
        set_color(ais, to_occ_color(shape.color))
        try:
            c_tuple = tuple(shape.color)
            if len(c_tuple) == 4 and c_tuple[3] < 1.0:
                set_transparency(ais, c_tuple[3])
        except Exception:
            pass

    if "alpha" in options:
        set_transparency(ais, options["alpha"])
    if "color" in options:
        set_color(ais, to_occ_color(options["color"]))
    if "rgba" in options:
        r, g, b, a = options["rgba"]
        set_color(ais, to_occ_color((r, g, b)))
        set_transparency(ais, a)
    if "edgecolor" in options:
        set_edge_color(ais, to_occ_color(options["edgecolor"]))

    return ais, shape


def to_occ_color(color) -> Quantity_Color:
    if isinstance(color, bd.Color):
        return color.wrapped.GetRGB()
    if not isinstance(color, QColor):
        if isinstance(color, tuple):
            if isinstance(color[0], int):
                color = QColor(*color)
            elif isinstance(color[0], float):
                color = QColor.fromRgbF(*color)
            else:
                raise ValueError("Unknown color format")
        else:
            color = QColor(color)

    return Quantity_Color(color.redF(), color.greenF(), color.blueF(), TOC_RGB)


def get_occ_color(obj: Union[AIS_InteractiveObject, Quantity_Color]) -> QColor:
    if isinstance(obj, AIS_InteractiveObject):
        color = Quantity_Color()
        obj.Color(color)
    else:
        color = obj

    return QColor.fromRgbF(color.Red(), color.Green(), color.Blue())


def set_color(ais: AIS_Shape, color: Quantity_Color) -> AIS_Shape:
    drawer = ais.Attributes()
    drawer.SetupOwnShadingAspect()
    drawer.ShadingAspect().SetColor(color)
    return ais


def set_edge_color(ais: AIS_Shape, color: Quantity_Color) -> AIS_Shape:
    """
    Sets edge color to a non-default independently of face color.
    """
    drawer = ais.Attributes()
    drawer.SetFaceBoundaryDraw(True)
    face_boundary_aspect = drawer.FaceBoundaryAspect()
    if face_boundary_aspect is None:
        face_boundary_aspect = Prs3d_LineAspect(color, Aspect_TOL_SOLID, 2.0)
        drawer.SetFaceBoundaryAspect(face_boundary_aspect)
    face_boundary_aspect.SetColor(color)
    return ais


def set_material(ais: AIS_Shape, material: Graphic3d_MaterialAspect) -> AIS_Shape:
    drawer = ais.Attributes()
    drawer.SetupOwnShadingAspect()
    drawer.ShadingAspect().SetMaterial(material)
    return ais


def set_transparency(ais: AIS_Shape, alpha: float) -> AIS_Shape:
    drawer = ais.Attributes()
    drawer.SetupOwnShadingAspect()
    drawer.ShadingAspect().SetTransparency(1.0 - alpha)
    return ais


def reload_build123d():
    mods = [
        m
        for m in list(sys.modules.keys())
        if m == "build123d" or m.startswith("build123d.")
    ]
    for m in sorted(mods, key=lambda x: x.count("."), reverse=True):
        try:
            reload(sys.modules[m])
        except Exception:
            pass

reload_cq = reload_build123d


def is_obj_empty(obj: Union[bd.Shape, bd.Builder]) -> bool:
    if isinstance(obj, bd.Builder):
        out = obj._output_obj() or getattr(obj, "part", None) or getattr(obj, "sketch", None) or getattr(obj, "line", None)
        if out is None:
            return True
        obj = out
    if hasattr(obj, "is_empty"):
        return bool(obj.is_empty)
    if hasattr(obj, "val"):
        try:
            if cq is not None and isinstance(obj.val(), cq.Vector):
                return True
        except Exception:
            pass
    return False
