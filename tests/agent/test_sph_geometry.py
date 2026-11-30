# -*- coding: utf-8 -*-
"""P2 geometry case: study schema, face->wall mapping, deck and prep."""
from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.deck_geometry import generate_geometry_deck
from cq_editor.agent.sph.geometry_case import prepare_geometry_case
from cq_editor.agent.sph.geometry_study import parse_geometry_study
from cq_editor.agent.sph.particles import fill_shape
from cq_editor.agent.sph.walls import wall_cards
from cq_editor.agent.fea.faces import FaceTable


def _items(shape, name="water"):
    return [{"name": name, "shape": shape}]


# --- study schema ---------------------------------------------------------

def test_study_requires_spacing():
    with pytest.raises(ValueError, match="spacing_m"):
        parse_geometry_study({"part": "water"})


def test_study_rejects_2d():
    with pytest.raises(ValueError, match="dimension=3"):
        parse_geometry_study({"spacing_m": 0.01, "dimension": 2})


def test_study_unknown_field():
    with pytest.raises(ValueError, match="未知字段"):
        parse_geometry_study({"spacing_m": 0.01, "bogus": 1})


def test_study_shrink_range():
    with pytest.raises(ValueError, match="shrink"):
        parse_geometry_study({"spacing_m": 0.01, "shrink": 1.0})


def test_study_gravity_triple():
    study = parse_geometry_study({"spacing_m": 0.01, "gravity": [0, -9.81, 0]})
    assert study.gravity == (0.0, -9.81, 0.0)
    with pytest.raises(ValueError, match="gravity"):
        parse_geometry_study({"spacing_m": 0.01, "gravity": [0, -9.81]})


def test_study_defaults():
    study = parse_geometry_study({"spacing_m": 0.005})
    assert study.rho == 1000.0 and study.walls == "auto"
    assert study.unit_scale == 1e-3 and study.dimension == 3


# --- wall mapping ---------------------------------------------------------

def test_auto_walls_cover_all_box_faces_inward():
    faces = FaceTable(_items(Box(100, 100, 100)))
    cards, info = wall_cards(faces, "auto")
    assert info["wall_count"] == 6
    assert info["skipped_curved"] == []
    # 6 walls x 4 lines (%rigid_wall, data, %rigid_wall_extent, 0)
    assert len(cards) == 24
    assert cards.count("%rigid_wall") == 6


def test_auto_walls_skip_curved_faces():
    faces = FaceTable(_items(Cylinder(radius=50, height=100)))
    cards, info = wall_cards(faces, "auto")
    # only the two flat end caps are planar
    assert info["wall_count"] == 2
    assert len(info["skipped_curved"]) >= 1


def test_explicit_wall_ref_and_flip():
    faces = FaceTable(_items(Box(100, 100, 100)))
    ref = next(iter(faces.by_id.values())).short_ref
    cards, info = wall_cards(faces, [{"face": ref, "flip": False}])
    assert info["wall_count"] == 1
    assert len(cards) == 4


def test_explicit_curved_wall_raises():
    faces = FaceTable(_items(Cylinder(radius=50, height=100)))
    curved = next(
        t.short_ref for t in faces.by_id.values() if t.surface != "PLANE"
    )
    with pytest.raises(SphError, match="非平面"):
        wall_cards(faces, [curved])


# --- deck -----------------------------------------------------------------

def test_deck_is_3d_with_correct_mass_and_rows():
    study = parse_geometry_study({"spacing_m": 0.01, "rho": 1000})
    points = fill_shape(Box(100, 100, 100), 0.01)
    faces = FaceTable(_items(Box(100, 100, 100)))
    cards, _ = wall_cards(faces, "auto")
    deck = generate_geometry_deck(study, points, cards)
    assert "%dimension\n3" in deck
    assert "%gravity\n0, -9.81, 0" in deck
    assert deck.count("%rigid_wall\n") == 6
    # mass = rho * dx^3 = 1000 * 1e-6 = 1e-3 kg
    assert "1.0000000000e-03" in deck
    rows = [l for l in deck.splitlines() if l.strip() and l.split()[0].isdigit()
            and "e-" in l]
    assert len(rows) == len(points) == 1000
    assert deck.rstrip().endswith("%end")


# --- case preparation -----------------------------------------------------

def test_prepare_writes_case_and_info(tmp_path):
    case_dir, name, checks, info = prepare_geometry_case(
        _items(Box(100, 100, 100)),
        {"study": {"spacing_m": 0.01, "part": "water"}},
        tmp_path,
    )
    assert (case_dir / "config.ini").is_file()
    assert (case_dir / "input" / "case.in").is_file()
    assert name == "case"
    assert info["case_kind"] == "geometry"
    assert info["particle_count"] == 1000
    assert info["wall_count"] == 6
    assert info["particle_mass"] == pytest.approx(1e-3)


def test_prepare_selects_named_part(tmp_path):
    items = _items(Box(100, 100, 100), "water") + _items(Box(50, 50, 50), "steel")
    _, _, _, info = prepare_geometry_case(
        items, {"study": {"spacing_m": 0.01, "part": "water"}}, tmp_path
    )
    assert info["part"] == "water"
    assert info["particle_count"] == 1000


def test_prepare_missing_part_raises(tmp_path):
    with pytest.raises(SphError, match="没有匹配"):
        prepare_geometry_case(
            _items(Box(10, 10, 10)),
            {"study": {"spacing_m": 0.01, "part": "nonexistent"}},
            tmp_path,
        )


def test_prepare_empty_items_raises(tmp_path):
    with pytest.raises(SphError, match="实体"):
        prepare_geometry_case([], {"study": {"spacing_m": 0.01}}, tmp_path)


# --- MPI-compatible deck variant ------------------------------------------

def test_mpi_compatible_deck_drops_rejected_cards():
    study = parse_geometry_study({"spacing_m": 0.01, "rho": 1000})
    points = fill_shape(Box(100, 100, 100), 0.01)
    faces = FaceTable(_items(Box(100, 100, 100)))
    cards, _ = wall_cards(faces, "auto")
    deck = generate_geometry_deck(study, points, cards, mpi_compatible=True)
    for card in ("%xsph", "%wall_extrap", "%density_reinit",
                 "%rigid_wall_mode", "%rigid_wall", "%hydrostatic"):
        assert card not in deck
    assert "%control_sph" in deck and "%time_integration\n1" in deck
    assert deck.rstrip().endswith("%end")


def test_prepare_mpi_drops_walls_and_flags(tmp_path):
    case_dir, _, _, info = prepare_geometry_case(
        _items(Box(100, 100, 100)),
        {"study": {"spacing_m": 0.01, "part": "water"}, "backend": "mpi"},
        tmp_path,
    )
    assert info["wall_count"] == 0
    assert info["mpi_walls_dropped"] is True
    assert info["particle_count"] == 1000
    deck = (case_dir / "input" / "case.in").read_text(encoding="utf-8")
    assert "%rigid_wall" not in deck and "%xsph" not in deck


def test_prepare_mpi_no_walls_requested_not_flagged(tmp_path):
    _, _, _, info = prepare_geometry_case(
        _items(Box(100, 100, 100)),
        {"study": {"spacing_m": 0.01, "part": "water", "walls": "none"},
         "backend": "mpi"},
        tmp_path,
    )
    assert info["wall_count"] == 0
    assert info["mpi_walls_dropped"] is False


# --- external STL source + node_set constraints -----------------------------

def test_study_stl_and_node_sets_fields():
    study = parse_geometry_study(
        {"spacing_m": 0.01, "stl": "part.stl",
         "node_sets": [{"name": "a", "ids": [1, 2]}]}
    )
    assert study.stl == "part.stl"
    assert study.node_sets == [{"name": "a", "ids": [1, 2]}]


def test_study_node_sets_non_list_raises():
    with pytest.raises(ValueError, match="node_sets"):
        parse_geometry_study({"spacing_m": 0.01, "node_sets": {"name": "a"}})


def test_prepare_stl_source_free_fluid(tmp_path):
    import build123d as bd

    bd.export_stl(Box(100, 100, 100), str(tmp_path / "box.stl"))
    case_dir, _, _, info = prepare_geometry_case(
        [], {"study": {"spacing_m": 0.02, "stl": "box.stl"}}, tmp_path
    )
    assert info["stl_source"] is True
    assert info["particle_count"] == 125
    assert info["wall_count"] == 0
    assert info["stl_walls_dropped"] is True
    deck = (case_dir / "input" / "case.in").read_text(encoding="utf-8")
    assert "%rigid_wall" not in deck


def test_prepare_stl_outside_workspace_raises(tmp_path):
    import build123d as bd

    outside = tmp_path.parent / "outside.stl"
    bd.export_stl(Box(100, 100, 100), str(outside))
    with pytest.raises(SphError, match="工作区"):
        prepare_geometry_case(
            [], {"study": {"spacing_m": 0.02, "stl": str(outside)}}, tmp_path
        )


def test_prepare_node_set_emits_cards(tmp_path):
    case_dir, _, _, info = prepare_geometry_case(
        _items(Box(100, 100, 100)),
        {"study": {"spacing_m": 0.01, "part": "water",
                   "node_sets": [{"name": "anchor",
                                  "region": {"min": [-0.05, -0.05, -0.05],
                                             "max": [0.05, -0.03, 0.05]}}]}},
        tmp_path,
    )
    assert info["node_set_count"] == 1
    assert info["constrained_particles"] > 0
    deck = (case_dir / "input" / "case.in").read_text(encoding="utf-8")
    assert "%node_set" in deck and "%boundary_spc" in deck
    assert "anchor 1 1 1 0 0 0" in deck