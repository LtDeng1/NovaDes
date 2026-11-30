# -*- coding: utf-8 -*-
"""80 mm flange, 30 mm bore and six M8 bolt holes on a 60 mm circle."""
import math

from build123d import *

OUTER_D = 80.0
BORE_D = 30.0
THICKNESS = 10.0
BOLT_HOLE_D = 8.0
BOLT_CIRCLE_D = 60.0
BOLT_COUNT = 6


def build_flange(
    outer_d=OUTER_D,
    bore_d=BORE_D,
    thickness=THICKNESS,
    bolt_hole_d=BOLT_HOLE_D,
    bolt_circle_d=BOLT_CIRCLE_D,
    bolt_count=BOLT_COUNT,
):
    body = Cylinder(
        outer_d / 2,
        thickness,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    body -= Pos(0, 0, -1) * Cylinder(
        bore_d / 2,
        thickness + 2,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    radius = bolt_circle_d / 2
    for index in range(bolt_count):
        angle = math.radians(360.0 * index / bolt_count)
        x = radius * math.cos(angle)
        y = radius * math.sin(angle)
        body -= Pos(x, y, -1) * Cylinder(
            bolt_hole_d / 2,
            thickness + 2,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
    return body


show_object(build_flange(), name="flange")