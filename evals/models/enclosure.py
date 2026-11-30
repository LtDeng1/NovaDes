# -*- coding: utf-8 -*-
"""Open-top enclosure: 60 x 40 x 25 mm outside, 2 mm wall, 2 mm floor."""
from build123d import *

LENGTH = 60.0
DEPTH = 40.0
HEIGHT = 25.0
WALL = 2.0


def build_enclosure(
    length=LENGTH, depth=DEPTH, height=HEIGHT, wall=WALL
):
    outer = Box(
        length, depth, height,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    inner = Pos(0, 0, wall) * Box(
        length - 2 * wall,
        depth - 2 * wall,
        height - wall + 1,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    return outer - inner


show_object(build_enclosure(), name="enclosure")