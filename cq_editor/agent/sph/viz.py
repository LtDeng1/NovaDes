# -*- coding: utf-8 -*-
"""Field colouring and AIS_PointCloud construction for SPH frames.

The OCCT viewport displays any AIS object, so particle frames render as a
per-vertex-coloured point cloud with zero extra dependencies.  Virtual
rigid-wall particles (BoundaryType != 0) are hidden by default; they are a
numerical boundary artefact, not fluid.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .common import SphError

SCALAR_FIELDS = {
    "pressure": "Pressure",
    "density": "Density",
    "von_mises": "VonMises",
    "damage": "Damage",
    "energy": "Energy",
    "epeff": "Epeff",
    "temperature": "Temp",
    "hsml": "Hsml",
    "failed": "Failed",
    "part_id": "PartId",
    "boundary_type": "BoundaryType",
}
FIELDS = ("velocity", "none", *SCALAR_FIELDS)


def field_values(frame: dict[str, Any], field: str) -> tuple[np.ndarray, str]:
    """Returns per-particle values and a display label for one field."""
    key = str(field or "velocity").strip().lower()
    if key in ("velocity", "speed"):
        velocity = frame["vectors"].get("Velocity")
        if velocity is None:
            raise SphError("帧缺少 Velocity 场")
        return np.linalg.norm(velocity, axis=1), "速度幅值"
    if key == "none":
        return np.ones(len(frame["points"])), "未着色"
    if key in SCALAR_FIELDS:
        name = SCALAR_FIELDS[key]
        values = frame["scalars"].get(name)
        if values is None:
            raise SphError("帧缺少 {} 场".format(name))
        return np.asarray(values, dtype=float), name
    raise SphError("未知场「{}」；可用：{}".format(field, ", ".join(FIELDS)))


def normalize(values: np.ndarray) -> np.ndarray:
    low = float(np.min(values))
    high = float(np.max(values))
    if high - low <= 1e-30:
        return np.full(len(values), 0.5)
    return (values - low) / (high - low)


def colormap(t: np.ndarray) -> np.ndarray:
    """Jet-style blue->cyan->green->yellow->red ramp, shape (n,3) in [0,1]."""
    t = np.clip(np.asarray(t, dtype=float), 0.0, 1.0)
    stops = [0.0, 0.25, 0.5, 0.75, 1.0]
    return np.column_stack(
        [
            np.interp(t, stops, [0.0, 0.0, 0.0, 1.0, 1.0]),
            np.interp(t, stops, [0.0, 1.0, 1.0, 1.0, 0.0]),
            np.interp(t, stops, [1.0, 1.0, 0.0, 0.0, 0.0]),
        ]
    )


_CLOUD_CLASS = None


def _point_cloud_class():
    """AIS_PointCloud plus the no-arg BoundingBox() that viewer.fit() calls.

    OCP binds only the base fill-in overload, which leaves the box void for
    point clouds.  The subclass keeps the bounds captured at construction
    and serves both call shapes; C++ display still uses the base class.
    """
    global _CLOUD_CLASS
    if _CLOUD_CLASS is None:
        from OCP.AIS import AIS_PointCloud
        from OCP.Bnd import Bnd_Box

        class SphPointCloud(AIS_PointCloud):
            _sph_bounds = None

            def BoundingBox(self, box=None):
                target = Bnd_Box() if box is None else box
                if self._sph_bounds is not None:
                    target.Update(*self._sph_bounds)
                return target

        _CLOUD_CLASS = SphPointCloud
    return _CLOUD_CLASS


def build_point_cloud(
    points: np.ndarray, colors: np.ndarray, point_size: float = 3.0
) -> Any:
    """Builds an AIS_PointCloud with per-vertex sRGB colours."""
    from OCP.Aspect import Aspect_TOM_O_POINT
    from OCP.Graphic3d import Graphic3d_ArrayOfPoints
    from OCP.Prs3d import Prs3d_PointAspect
    from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
    from OCP.gp import gp_Pnt

    count = len(points)
    array = Graphic3d_ArrayOfPoints(count, theHasVColors=True)
    white = Quantity_Color(1.0, 1.0, 1.0, Quantity_TOC_sRGB)
    for position, color in zip(points, colors):
        array.AddVertex(
            gp_Pnt(float(position[0]), float(position[1]), float(position[2])),
            Quantity_Color(
                float(color[0]), float(color[1]), float(color[2]),
                Quantity_TOC_sRGB,
            ),
        )
    cloud = _point_cloud_class()()
    cloud.SetPoints(array)
    if count:
        low = points.min(axis=0)
        high = points.max(axis=0)
        cloud._sph_bounds = (
            float(low[0]), float(low[1]), float(low[2]),
            float(high[0]), float(high[1]), float(high[2]),
        )
    cloud.Attributes().SetPointAspect(
        Prs3d_PointAspect(Aspect_TOM_O_POINT, white, max(1.0, float(point_size)))
    )
    return cloud


def frame_cloud(
    frame: dict[str, Any],
    field: str = "velocity",
    fluid_only: bool = True,
    point_size: float = 3.0,
    percentile: float = 95.0,
) -> tuple[Any, dict[str, Any]]:
    """One VTK frame -> (AIS point cloud, display info).

    Colour scaling clips at ``percentile`` so a few splash outliers do not
    flatten the whole field to one colour; info reports both the true and
    the colour range.  percentile=100 keeps the full min-max scale.
    """
    points = frame["points"]
    mask = np.ones(len(points), dtype=bool)
    boundary = frame["scalars"].get("BoundaryType")
    if fluid_only and boundary is not None:
        mask = np.asarray(boundary) == 0
    values, label = field_values(frame, field)
    values = values[mask]
    if len(values):
        true_min = float(np.min(values))
        true_max = float(np.max(values))
        pct = min(100.0, max(1.0, float(percentile)))
        lo = float(np.percentile(values, 100.0 - pct))
        hi = float(np.percentile(values, pct))
        if hi - lo <= 1e-30:
            lo, hi = true_min, true_max
        scaled = (
            np.full(len(values), 0.5)
            if hi - lo <= 1e-30
            else np.clip((values - lo) / (hi - lo), 0.0, 1.0)
        )
        colors = colormap(scaled)
    else:
        true_min = true_max = lo = hi = None
        colors = np.zeros((0, 3))
    cloud = build_point_cloud(points[mask], colors, point_size)
    info = {
        "particles": int(mask.sum()),
        "total_particles": len(points),
        "field": label,
        "value_min": true_min,
        "value_max": true_max,
        "color_min": lo,
        "color_max": hi,
    }
    return cloud, info


__all__ = [
    "FIELDS",
    "SCALAR_FIELDS",
    "build_point_cloud",
    "colormap",
    "field_values",
    "frame_cloud",
    "normalize",
]