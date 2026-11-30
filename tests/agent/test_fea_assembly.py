# -*- coding: utf-8 -*-
"""Bonded assembly meshing, connectivity checks and *TIE surfaces."""
from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Pos

from cq_editor.agent.fea.assembly_mesh import check_connected, combine, tie_blocks
from cq_editor.agent.fea.c3d10 import c3d10_elements
from cq_editor.agent.fea.deck import write_deck
from cq_editor.agent.fea.faces import FaceTable
from cq_editor.agent.fea.netgen_mesh import netgen_available
from cq_editor.agent.fea.part_mesh import mesh_study
from cq_editor.agent.fea.study import parse_study

pytestmark = pytest.mark.skipif(
    not netgen_available(), reason="netgen is not installed"
)

ITEMS = [
    {"name": "a", "shape": Pos(0, 0, 0) * Box(20, 20, 10)},
    {"name": "b", "shape": Pos(0, 0, 10) * Box(20, 20, 10)},
]


def _study(connections=None):
    return parse_study(
        {
            "fixtures": [{"faces": ["object:a/face:5"], "type": "fixed"}],
            "loads": [
                {
                    "faces": ["object:b/face:6"],
                    "type": "force",
                    "vector_N": [0, 0, -10],
                }
            ],
            "mesh": {"size_mm": 8},
            "material": "steel",
            "connections": connections
            if connections is not None
            else [
                {
                    "between": ["object:a", "object:b"],
                    "faces_a": ["object:a/face:6"],
                    "faces_b": ["object:b/face:5"],
                }
            ],
        }
    )


@pytest.fixture()
def assembly():
    faces = FaceTable(ITEMS)
    study = _study()
    volume, materials = mesh_study(ITEMS, study, faces, 180)
    return faces, study, volume, materials


def test_combine_offsets_nodes_elements_and_parts(assembly):
    _, _, volume, _ = assembly

    assert volume.part_names == ("object:a", "object:b")
    assert volume.domains == 2
    assert len(volume.part_of) == volume.element_count
    assert sorted(np.unique(volume.part_of).tolist()) == [0, 1]
    assert (volume.part_of == 0).sum() > 0
    assert (volume.part_of == 1).sum() > 0
    assert len(volume.faces) == 12
    assert len(volume.boundary) == len(volume.boundary_face)
    assert np.unique(volume.tets).size <= volume.node_count
    assert volume.tets.max() < volume.node_count


def test_tie_blocks_cover_both_sides_and_choose_the_slave(assembly):
    faces, study, volume, _ = assembly
    surfaces, ties = tie_blocks(volume, study.connections, faces, 0.1)

    assert [item.name for item in surfaces] == ["S0A", "S0B"]
    assert all(item.rows for item in surfaces)
    assert {item.name: len(item.rows) for item in surfaces} == {
        "S0A": len(surfaces[0].rows),
        "S0B": len(surfaces[1].rows),
    }
    tie = ties[0]
    assert tie.name == "TIE0"
    assert tie.tolerance == pytest.approx(0.1)
    if len(surfaces[0].rows) >= len(surfaces[1].rows):
        assert (tie.slave, tie.master) == ("S0A", "S0B")
    else:
        assert (tie.slave, tie.master) == ("S0B", "S0A")
    first_part = int(np.flatnonzero(volume.part_of == 0)[-1])
    second_part = int(np.flatnonzero(volume.part_of == 1)[0])
    assert all(element <= first_part for element, _ in surfaces[0].rows)
    assert all(element >= second_part for element, _ in surfaces[1].rows)


def test_connectivity_requires_a_bonded_path_to_a_fixed_part(assembly):
    faces, study, volume, _ = assembly

    check_connected(volume, study.fixtures, study.connections, faces)
    with pytest.raises(ValueError, match="没有通过绑定"):
        check_connected(volume, study.fixtures, (), faces)
    with pytest.raises(ValueError, match="固定"):
        check_connected(
            volume,
            (),
            study.connections,
            faces,
        )


def test_connections_must_name_faces_of_the_right_and_distinct_parts(assembly):
    faces, study, volume, _ = assembly
    wrong = study.connections[0]
    with pytest.raises(ValueError, match="faces_b"):
        tie_blocks(
            volume,
            [
                type(wrong)(
                    wrong.a,
                    wrong.b,
                    wrong.faces_a,
                    ("object:a/face:5",),
                )
            ],
            faces,
            0.1,
        )
    with pytest.raises(ValueError, match="同一个零件"):
        tie_blocks(
            volume,
            [type(wrong)("object:a", "object:a", wrong.faces_a, wrong.faces_b)],
            faces,
            0.1,
        )
    with pytest.raises(ValueError, match="未找到零件"):
        tie_blocks(
            volume,
            [type(wrong)("object:a", "object:zz", wrong.faces_a, wrong.faces_b)],
            faces,
            0.1,
        )


def test_assembly_deck_uses_c3d10_and_ties_before_the_step(assembly, tmp_path):
    faces, study, volume, materials = assembly
    surfaces, ties = tie_blocks(volume, study.connections, faces, 0.1)
    from cq_editor.agent.fea.loads import nodal_forces
    from cq_editor.agent.fea.part_mesh import density_of_element
    from cq_editor.agent.fea.supports import supports_of

    supports = supports_of(volume, study.fixtures, faces)
    forces = nodal_forces(
        volume,
        study.loads,
        faces,
        density_of_element(volume.part_of, materials),
    )
    elements = c3d10_elements(volume.nodes, volume.tets)
    target = tmp_path / "assembly.inp"
    counts = write_deck(
        target,
        volume.nodes,
        elements,
        volume.part_of,
        materials,
        supports.held,
        supports.frames,
        forces,
        surfaces=surfaces,
        ties=ties,
    )
    lines = target.read_text(encoding="ascii").splitlines()

    assert counts["parts"] == 2
    assert counts["surfaces"] == sum(len(item.rows) for item in surfaces)
    assert counts["ties"] == 1
    assert lines.count("*ELEMENT, TYPE=C3D10, ELSET=PART0") == 1
    assert lines.count("*ELEMENT, TYPE=C3D10, ELSET=PART1") == 1
    tie_line = next(
        index for index, line in enumerate(lines) if line.startswith("*TIE, NAME=TIE0")
    )
    assert tie_line < lines.index("*STEP, NAME=NOVADES-STATIC")
    assert np.allclose(forces.sum(axis=0), [0.0, 0.0, -10.0])