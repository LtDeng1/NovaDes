# -*- coding: utf-8 -*-
"""60 x 40 mm L bracket, 6 mm stock, base and wall bores."""
from build123d import *

LENGTH = 60.0
DEPTH = 40.0
HEIGHT = 30.0
THICKNESS = 6.0
BASE_HOLE_D = 6.0
WALL_HOLE_D = 8.0


def build_bracket(
    length=LENGTH,
    depth=DEPTH,
    height=HEIGHT,
    thickness=THICKNESS,
    base_hole_d=BASE_HOLE_D,
    wall_hole_d=WALL_HOLE_D,
):
    base = Box(length, depth, thickness)
    wall_center = (0, depth / 2 - thickness / 2, thickness / 2 + height / 2)
    body = base + Pos(*wall_center) * Box(length, thickness, height)
    for x in (-length / 2 + 10, length / 2 - 10):
        body -= Pos(x, 0, 0) * Cylinder(base_hole_d / 2, thickness + 2)
    body -= (
        Pos(*wall_center)
        * Rot(90, 0, 0)
        * Cylinder(wall_hole_d / 2, thickness + 2)
    )
    return body


show_object(build_bracket(), name="bracket")