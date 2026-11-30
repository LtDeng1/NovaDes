# -*- coding: utf-8 -*-
"""BRep-native lattice filling: count, units, mass and guards."""
from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.particles import fill_shape, particle_mass


def test_box_fill_counts_and_units():
    box = Box(100, 100, 100)  # mm, centred at origin
    points = fill_shape(box, spacing_m=0.01, shrink=0.5)  # 10 mm spacing
    assert points.shape == (1000, 3)
    # lattice -45..45 mm step 10 -> +-0.045 m, strictly inside +-0.05 m
    assert np.all(np.abs(points) <= 0.045 + 1e-9)
    assert points.min() == pytest.approx(-0.045)
    assert points.max() == pytest.approx(0.045)


def test_particle_mass_scales_with_dimension():
    assert particle_mass(1000.0, 0.01, 3) == pytest.approx(1e-3)
    assert particle_mass(1000.0, 0.01, 2) == pytest.approx(0.1)


def test_cylinder_fills_fewer_than_bbox():
    cyl = Cylinder(radius=50, height=100)  # mm
    points = fill_shape(cyl, spacing_m=0.01, shrink=0.5)
    bbox_count = 1000  # 100x100x100 bounding lattice
    assert 0 < len(points) < bbox_count
    # every kept point is within the radius (in metres)
    radial = np.hypot(points[:, 0], points[:, 1])
    assert radial.max() <= 0.05 + 1e-9


def test_offset_box_respects_position():
    box = Box(20, 20, 20).translate((100, 0, 0))
    points = fill_shape(box, spacing_m=0.01, shrink=0.5)
    assert points[:, 0].min() >= 0.09
    assert points[:, 0].max() <= 0.11


def test_empty_shape_raises():
    from build123d import Compound

    with pytest.raises(SphError, match="实体"):
        fill_shape(Compound([]), spacing_m=0.01)


def test_spacing_too_large_raises():
    with pytest.raises(SphError, match="未生成任何内部粒子"):
        fill_shape(Box(10, 10, 10), spacing_m=1.0)


def test_invalid_spacing_raises():
    with pytest.raises(SphError, match="spacing_m"):
        fill_shape(Box(10, 10, 10), spacing_m=0.0)


def test_candidate_cap_guards_memory():
    with pytest.raises(SphError, match="候选规模过大"):
        fill_shape(Box(100, 100, 100), spacing_m=0.001, max_candidates=100)