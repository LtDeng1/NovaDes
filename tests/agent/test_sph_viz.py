# -*- coding: utf-8 -*-
"""Field colouring, wall filtering and AIS point-cloud construction."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.viz import (
    build_point_cloud,
    colormap,
    field_values,
    frame_cloud,
    normalize,
)


def _frame():
    return {
        "points": np.array(
            [[0.0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]
        ),
        "vectors": {
            "Velocity": np.array(
                [[3.0, 4.0, 0], [0, 0, 0], [1, 0, 0], [0, 2, 0]]
            )
        },
        "scalars": {
            "Pressure": np.array([10.0, 20.0, 30.0, 40.0]),
            "BoundaryType": np.array([0, 0, 1, 1]),
        },
    }


def test_velocity_field_is_the_vector_norm():
    values, label = field_values(_frame(), "velocity")
    assert values[0] == pytest.approx(5.0)
    assert label == "速度幅值"


def test_scalar_field_lookup():
    values, label = field_values(_frame(), "pressure")
    assert values.tolist() == [10, 20, 30, 40]
    assert label == "Pressure"


def test_unknown_field_lists_the_options():
    with pytest.raises(SphError, match="未知场"):
        field_values(_frame(), "color")


def test_normalize_handles_a_constant_field():
    assert normalize(np.array([7.0, 7.0])).tolist() == [0.5, 0.5]
    ramp = normalize(np.array([0.0, 5.0, 10.0]))
    assert ramp.tolist() == [0.0, 0.5, 1.0]


def test_colormap_endpoints_and_shape():
    colors = colormap(np.array([0.0, 0.5, 1.0]))
    assert colors.shape == (3, 3)
    assert colors[0].tolist() == [0.0, 0.0, 1.0]  # blue
    assert colors[2].tolist() == [1.0, 0.0, 0.0]  # red
    assert np.all((colors >= 0) & (colors <= 1))


def test_frame_cloud_hides_virtual_wall_particles():
    cloud, info = frame_cloud(_frame(), "pressure", fluid_only=True)
    assert info["particles"] == 2
    assert info["total_particles"] == 4
    assert info["value_min"] == 10.0 and info["value_max"] == 20.0
    assert cloud.GetPoints().VertexNumber() == 2


def test_percentile_clipping_keeps_outliers_from_flattening_colours():
    frame = _frame()
    frame["scalars"]["Pressure"] = np.array([1.0, 2.0, 3.0, 1000.0])
    _, info = frame_cloud(frame, "pressure", fluid_only=False, percentile=95.0)
    assert info["value_max"] == 1000.0
    assert info["color_max"] < 1000.0
    _, full = frame_cloud(frame, "pressure", fluid_only=False, percentile=100.0)
    assert full["color_max"] == 1000.0


def test_frame_cloud_can_keep_walls():
    _, info = frame_cloud(_frame(), "pressure", fluid_only=False)
    assert info["particles"] == 4


def test_build_point_cloud_colours_every_vertex():
    points = np.random.default_rng(0).random((50, 3))
    colors = colormap(normalize(points[:, 0]))
    cloud = build_point_cloud(points, colors, point_size=4.0)
    array = cloud.GetPoints()
    assert array.VertexNumber() == 50
    assert array.HasVertexColors()


def test_point_cloud_supports_the_no_arg_bounding_box():
    # viewer.fit() calls ais.BoundingBox() with no arguments; OCP's base
    # AIS_PointCloud only binds the fill-in overload.
    from OCP.Bnd import Bnd_Box

    points = np.array([[0.0, 0, 0], [1.0, 2.0, 3.0]])
    cloud = build_point_cloud(points, colormap(np.array([0.0, 1.0])))
    box = cloud.BoundingBox()
    assert not box.IsVoid()
    corner_min, corner_max = box.CornerMin(), box.CornerMax()
    assert corner_min.X() == pytest.approx(0.0)
    assert corner_max.Y() == pytest.approx(2.0)
    filled = Bnd_Box()
    cloud.BoundingBox(filled)
    assert not filled.IsVoid()