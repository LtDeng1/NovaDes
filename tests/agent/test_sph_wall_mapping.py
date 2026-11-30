# -*- coding: utf-8 -*-
"""Container/curved wall mapping, the 8-wall budget and study extensions."""
from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder

from cq_editor.agent.fea.faces import FaceTable
from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.curved_walls import facet_cylinder
from cq_editor.agent.sph.geometry_study import parse_geometry_study
from cq_editor.agent.sph.wall_mapping import map_walls


def _ft(shape, name="o"):
    return FaceTable([{"name": name, "shape": shape}])


def _study(**kw):
    return parse_geometry_study({"spacing_m": 0.01, **kw})


def _cup():
    return Cylinder(radius=50, height=100) - Cylinder(radius=40, height=100).translate((0, 0, 10))


# --- study extensions -----------------------------------------------------

def test_study_material_preset_and_override():
    assert _study(material="oil").rho == 900.0
    assert _study(material="oil", rho=800).rho == 800.0
    with pytest.raises(SphError, match="未知材料"):
        _study(material="nope")


def test_study_wall_facets_budget_range():
    assert _study(wall_facets=4).wall_facets == 4
    with pytest.raises(ValueError, match="wall_facets"):
        _study(wall_facets=9)


def test_study_walls_none_allowed():
    assert _study(walls="none").walls == "none"


def test_study_container_faces_must_be_list():
    with pytest.raises(ValueError, match="container_faces"):
        _study(container_faces="face:1")


# --- mapping --------------------------------------------------------------

def test_box_fluid_auto_six_walls():
    study = _study()
    cards, info = map_walls(_ft(Box(100, 100, 100)), None, study, np.zeros(3), 1e-3)
    assert info["wall_count"] == 6
    assert cards.count("%rigid_wall") == 6


def test_container_planar_inner_faces_not_flipped():
    tank = Box(120, 120, 120) - Box(100, 100, 100)
    study = _study(container="tank", spacing_m=0.02)
    cards, info = map_walls(
        _ft(Box(90, 90, 90), "f"), _ft(tank, "tank"), study, np.zeros(3), 1e-3
    )
    assert info["wall_count"] == 6  # six inner faces of the sealed cavity
    assert all(w.startswith("tank/") for w in info["walls"])


def test_container_suppresses_fluid_auto_walls():
    tank = Box(120, 120, 120) - Box(100, 100, 100)
    study = _study(container="tank", spacing_m=0.02)  # walls defaults auto
    _, info = map_walls(
        _ft(Box(90, 90, 90), "f"), _ft(tank, "tank"), study, np.zeros(3), 1e-3
    )
    assert all(w.startswith("tank/") for w in info["walls"])  # no fluid walls


def test_cup_curved_face_is_faceted_within_budget():
    study = _study(container="cup")
    centroid = np.array([0.0, 0.0, -0.005])
    cards, info = map_walls(
        _ft(Cylinder(radius=35, height=80), "f"), _ft(_cup(), "cup"),
        study, centroid, 1e-3,
    )
    assert info["wall_count"] == 2  # bottom plane + one faceted cylinder
    assert sum(info["faceted"].values()) == 7
    assert cards.count("%rigid_wall") == 8  # 1 + 7, at the solver limit
    assert not info["wall_truncated"]


def test_budget_truncates_planar_walls():
    study = _study(wall_facets=3)
    _, info = map_walls(_ft(Box(100, 100, 100)), None, study, np.zeros(3), 1e-3)
    assert info["wall_count"] == 3
    assert info["wall_truncated"] is True


def test_curved_skipped_when_budget_exhausted():
    study = _study(container="cup", wall_facets=1)  # only the bottom fits
    centroid = np.array([0.0, 0.0, -0.005])
    _, info = map_walls(
        _ft(Cylinder(radius=35, height=80), "f"), _ft(_cup(), "cup"),
        study, centroid, 1e-3,
    )
    assert info["wall_count"] == 1
    assert info["skipped_curved"]  # cylinder could not be faceted


def test_facet_normals_point_toward_fluid():
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder

    cup = _cup()
    inner = None
    for face in cup.faces():
        adaptor = BRepAdaptor_Surface(face.wrapped)
        if adaptor.GetType() == GeomAbs_Cylinder and abs(adaptor.Cylinder().Radius() - 40) < 1e-6:
            inner = face
            break
    assert inner is not None
    centroid = np.array([0.0, 0.0, -0.005])
    cards, n = facet_cylinder(inner, 6, centroid, 1e-3)
    assert n == 6
    # each data line: flag, part, t, px,py,pz, nx,ny,nz ; normal points inward
    for line in cards:
        if line.startswith("1, "):
            fields = [float(x) for x in line.split(",")]
            point = np.array(fields[3:6])
            normal = np.array(fields[6:9])
            assert np.dot(normal, centroid - point) > 0