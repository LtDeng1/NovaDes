# -*- coding: utf-8 -*-
"""Geometry text for the topology inspector.

The inspector builds a row per solid/face/edge/vertex. This module keeps the
formatting out of the widget: millimetre units, readable type names, and
on-demand details (centre, normal, midpoint, radius) for the selected row.
"""

SURFACE_LABELS = {
    "PLANE": "平面",
    "CYLINDER": "圆柱面",
    "CONE": "圆锥面",
    "SPHERE": "球面",
    "TORUS": "圆环面",
    "BSPLINE": "B样条曲面",
    "BEZIER": "贝塞尔曲面",
    "REVOLUTION": "旋转曲面",
    "EXTRUSION": "拉伸曲面",
    "OFFSET": "偏置曲面",
    "OTHER": "其他曲面",
}

CURVE_LABELS = {
    "LINE": "直线",
    "CIRCLE": "圆/圆弧",
    "ELLIPSE": "椭圆",
    "HYPERBOLA": "双曲线",
    "PARABOLA": "抛物线",
    "BSPLINE": "B样条曲线",
    "BEZIER": "贝塞尔曲线",
    "OFFSET": "偏置曲线",
    "OTHER": "其他曲线",
}


def _num(value, places=2):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number) < 0.0005:
        number = 0.0
    if number and abs(number) < 0.005:
        return "{:.3g}".format(number)
    return "{:,.{}f}".format(number, places)


def _compact_num(value, places=2):
    text = _num(value, places)
    if "e" in text.lower():
        return text
    text = text.replace(",", "")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _point(point, places=2):
    try:
        return "({}, {}, {})".format(
            _compact_num(point.X, places),
            _compact_num(point.Y, places),
            _compact_num(point.Z, places),
        )
    except Exception:
        return str(point)


def _triple(values, places=2):
    try:
        return "({}, {}, {})".format(*[_compact_num(v, places) for v in values])
    except Exception:
        return str(values)


def _label(value, table):
    raw = str(value or "").split(".")[-1].upper()
    return table.get(raw, raw or "未知")


def _safe_attr(obj, name):
    try:
        return getattr(obj, name)
    except Exception:
        return None


def shape_info(shape):
    """Formats a part/sketch-like object, falling back to its string form."""
    try:
        if getattr(shape, "volume", 0):
            return solid_info(shape)
    except Exception:
        pass
    try:
        if getattr(shape, "area", 0):
            return face_info(shape)
    except Exception:
        pass
    return str(shape), str(shape)


def solid_info(solid):
    parts = []
    try:
        parts.append("体积 {} mm³".format(_num(solid.volume)))
    except Exception:
        pass
    try:
        size = solid.bounding_box().size
        parts.append(
            "包围盒 {}×{}×{} mm".format(
                _num(size.X), _num(size.Y), _num(size.Z)
            )
        )
    except Exception:
        pass
    if not parts:
        parts.append(str(solid))
    return " · ".join(parts), "\n".join(parts)


def face_info(face):
    label = _label(_safe_attr(face, "geom_type"), SURFACE_LABELS)
    parts = []
    try:
        parts.append("面积 {} mm²".format(_num(face.area)))
    except Exception:
        pass
    parts.append(label)
    return " · ".join(parts), "\n".join(parts)


def edge_info(edge):
    label = _label(_safe_attr(edge, "geom_type"), CURVE_LABELS)
    parts = []
    try:
        parts.append("长度 {} mm".format(_num(edge.length)))
    except Exception:
        pass
    parts.append(label)
    return " · ".join(parts), "\n".join(parts)


def vertex_info(vertex):
    value = "({}, {}, {}) mm".format(
        _num(vertex.X), _num(vertex.Y), _num(vertex.Z)
    )
    return value, value


def group_info(kind, shapes):
    """Summarises a whole solids/faces/edges/vertices group."""
    try:
        if kind == "solid":
            total = sum(float(s.volume) for s in shapes)
            return "总体积 {} mm³".format(_num(total))
        if kind == "face":
            total = sum(float(f.area) for f in shapes)
            return "总面积 {} mm²".format(_num(total))
        if kind == "edge":
            total = sum(float(e.length) for e in shapes)
            return "总长度 {} mm".format(_num(total))
        if kind == "vertex":
            xs = [float(v.X) for v in shapes]
            ys = [float(v.Y) for v in shapes]
            zs = [float(v.Z) for v in shapes]
            return "包围盒 {}×{}×{} mm".format(
                _num(max(xs) - min(xs)),
                _num(max(ys) - min(ys)),
                _num(max(zs) - min(zs)),
            )
    except Exception:
        pass
    return ""


def plane_info(plane):
    try:
        return "法向 {}".format(_triple(plane.z_dir))
    except Exception:
        return ""


def enrich(kind, obj, basic):
    """Adds expensive details to the text/tooltip of the selected row."""
    lines = _detail_lines(kind, obj)
    if not lines:
        return basic, basic
    tooltip = basic + "\n" + "\n".join(lines)
    if kind == "solid":
        return basic, tooltip
    # The pane is narrow: show one extra field and leave the rest to the
    # tooltip, instead of forcing the column to elide a wall of coordinates.
    return basic + " · " + lines[0], tooltip


def _detail_lines(kind, obj):
    lines = []
    if kind == "solid":
        try:
            lines.append("中心 {}".format(_point(obj.center())))
        except Exception:
            pass
    elif kind == "face":
        radius = _safe_attr(obj, "radius")
        if radius is not None:
            lines.append("半径 {} mm".format(_num(radius)))
        center = None
        try:
            center = obj.center()
            lines.append("中心 {}".format(_point(center)))
        except Exception:
            pass
        try:
            normal = obj.normal_at(center or obj.center())
            lines.append("法向 {}".format(_point(normal)))
        except Exception:
            pass
    elif kind == "edge":
        radius = _safe_attr(obj, "radius")
        if radius is not None:
            lines.append("半径 {} mm".format(_num(radius)))
        try:
            lines.append("中点 {}".format(_point(obj.position_at(0.5))))
        except Exception:
            pass
        arc_center = _safe_attr(obj, "arc_center")
        if arc_center is not None:
            lines.append("圆心 {}".format(_point(arc_center)))
    return lines
