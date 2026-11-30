# -*- coding: utf-8 -*-
"""CalculiX deck text and .dat postprocessing for C3D10 studies."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.fea.c3d10 import c3d10_elements
from cq_editor.agent.fea.datfile import read_dat_text
from cq_editor.agent.fea.deck import SurfaceBlock, Tie, write_deck
from cq_editor.agent.fea.loads import nodal_forces
from cq_editor.agent.fea.materials import material_from_spec
from cq_editor.agent.fea.post import build_outcome
from cq_editor.agent.fea.post_checks import face_ids
from cq_editor.agent.fea.study import Fixture, Load
from cq_editor.agent.fea.supports import supports_of
from fea_support import TinyFaces, face_ref, synthetic_dat, tet_mesh


def _case():
    volume = tet_mesh()
    faces = TinyFaces()
    supports = supports_of(volume, [Fixture((face_ref(0),), "fixed")], faces)
    forces = nodal_forces(
        volume,
        [Load((face_ref(2),), "force", vector=(3.0, 4.0, 5.0))],
        faces,
        np.zeros(1),
    )
    elements = c3d10_elements(volume.nodes, volume.tets)
    return volume, faces, supports, forces, elements


def test_deck_has_c3d10_material_boundary_loads_and_prints(tmp_path):
    volume, _, supports, forces, elements = _case()
    material = material_from_spec("steel")
    target = tmp_path / "part.inp"
    counts = write_deck(
        target,
        volume.nodes,
        elements,
        volume.part_of,
        [material],
        supports.held,
        supports.frames,
        forces,
    )
    text = target.read_text(encoding="ascii")
    lines = text.splitlines()

    assert counts == {
        "nodes": 10,
        "elements": 1,
        "parts": 1,
        "surfaces": 0,
        "ties": 0,
    }
    assert "*ELEMENT, TYPE=C3D10, ELSET=PART0" in text
    assert "*MATERIAL, NAME=MATERIAL0" in text
    assert "*ELASTIC" in text
    assert "2.100000000000e+05, 3.000000000000e-01" in text
    assert "*SOLID SECTION, ELSET=PART0, MATERIAL=MATERIAL0" in text
    element_line = lines[lines.index("*ELEMENT, TYPE=C3D10, ELSET=PART0") + 1]
    assert len(element_line.split(", ")) == 11
    assert "*NSET, NSET=NHELD" in text
    boundary = lines.index("*BOUNDARY")
    assert len(lines[boundary + 1:boundary + 19]) == 18
    assert "*CLOAD" in text
    assert "*NODE PRINT, NSET=NALL, GLOBAL=YES" in text
    assert "*NODE PRINT, NSET=NHELD, TOTALS=NO, GLOBAL=YES" in text
    assert "*EL PRINT, ELSET=PART0" in text
    assert "*END STEP" in text


def test_deck_writes_ties_before_the_step_and_transforms_loads(tmp_path):
    volume, _, supports, forces, elements = _case()
    frame = np.array(
        [
            [0.0, 1.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    local = forces.copy()
    local[8] = (1.0, 2.0, 3.0)
    target = tmp_path / "assembly.inp"
    counts = write_deck(
        target,
        volume.nodes,
        elements,
        volume.part_of,
        [material_from_spec("steel")],
        supports.held,
        {8: frame},
        local,
        surfaces=[
            SurfaceBlock("SLAVE", ((0, 1),)),
            SurfaceBlock("MASTER", ((0, 2),)),
        ],
        ties=[Tie("TIE0", "SLAVE", "MASTER", 0.1)],
    )
    text = target.read_text(encoding="ascii")
    lines = text.splitlines()

    assert counts["surfaces"] == 2 and counts["ties"] == 1
    tie_line = next(index for index, line in enumerate(lines) if line.startswith("*TIE, NAME=TIE0"))
    step_line = lines.index("*STEP, NAME=NOVADES-STATIC")
    assert tie_line < step_line
    assert "*SURFACE, NAME=SLAVE, TYPE=ELEMENT" in text
    assert "1, S1" in text and "1, S2" in text
    assert "*TRANSFORM, NSET=T9, TYPE=R" in text
    loads = {
        int(parts[1]): float(parts[2])
        for parts in (
            line.split(", ")
            for line in lines[lines.index("*CLOAD") + 1:]
            if line.startswith("9, ")
        )
    }
    assert [loads[1], loads[2], loads[3]] == pytest.approx(
        (frame.T @ np.asarray([1.0, 2.0, 3.0])).tolist()
    )


def test_deck_rejects_missing_or_mismatched_elements(tmp_path):
    volume, _, supports, forces, elements = _case()
    material = [material_from_spec("steel")]
    with pytest.raises(ValueError, match="没有单元"):
        write_deck(
            tmp_path / "a.inp",
            volume.nodes,
            np.zeros((0, 10), dtype=np.int64),
            np.zeros(0, dtype=np.int64),
            material,
            supports.held,
            {},
            forces,
        )
    with pytest.raises(ValueError, match="part_of"):
        write_deck(
            tmp_path / "b.inp",
            volume.nodes,
            elements,
            np.zeros(2, dtype=np.int64),
            material,
            supports.held,
            {},
            forces,
        )


def test_dat_parser_and_outcome_report_stress_and_displacement():
    volume, _, supports, forces, elements = _case()
    dat = read_dat_text(synthetic_dat(volume, forces, supports.held))
    material = material_from_spec("steel")
    outcome = build_outcome(
        volume,
        elements,
        dat,
        forces,
        supports,
        volume.part_of,
        [material],
        (
            {"kind": "stress", "label": "Stress"},
            {
                "kind": "displacement",
                "label": "Tip travel",
                "limit_mm": 0.02,
                "faces": (face_ref(2),),
            },
        ),
        2.0,
        "ccx-test",
    )
    summary = outcome.summary

    assert dat["U"].shape == (10, 4)
    assert dat["RF"].shape == (6, 4)
    assert dat["S"].shape == (4, 8)
    assert summary["max_von_mises_mpa"] == pytest.approx(100.0)
    assert summary["max_von_mises_gauss_mpa"] == pytest.approx(100.0)
    assert summary["max_displacement_mm"] == pytest.approx(0.01)
    assert summary["safety_factor"] == pytest.approx(2.35)
    assert summary["yield_mpa"] == pytest.approx(235.0)
    assert summary["applied_force_n"] == pytest.approx([3.0, 4.0, 5.0])
    assert summary["reaction_force_n"] == pytest.approx([-3.0, -4.0, -5.0])
    assert [item["status"] for item in summary["checks"]] == [
        "passes",
        "passes",
    ]
    assert summary["findings"] == []
    assert summary["parts"][0]["max_von_mises_mpa"] == pytest.approx(100.0)
    assert summary["weakest_part"] == 0
    assert summary["solver"] == "ccx-test"
    assert outcome.displacement.shape == (10, 3)


def test_displacement_checks_accept_a_bare_face_only_when_unique():
    from types import SimpleNamespace

    volume = tet_mesh()
    assert face_ids(volume, ["face:3"]) == {2}
    assert face_ids(volume, [face_ref(2), "face:3"]) == {2}
    with pytest.raises(ValueError, match="未找到"):
        face_ids(volume, ["face:99"])
    duplicated = SimpleNamespace(
        faces={
            **volume.faces,
            99: SimpleNamespace(id=99, ref="object:other/face:3", short_ref="other/face:3"),
        }
    )
    with pytest.raises(ValueError, match="不唯一"):
        face_ids(duplicated, ["face:3"])


def test_outcome_rejects_unbalanced_or_incomplete_dat():
    volume, _, supports, forces, elements = _case()
    material = [material_from_spec("steel")]
    unbalanced = synthetic_dat(volume, forces, supports.held).replace(
        " forces (fx,fy,fz) for set NHELD",
        " forces (fx,fy,fz) for set NHELD",
    )
    data = read_dat_text(unbalanced)
    data["RF"][:, 1:] = 0.0
    with pytest.raises(ValueError, match="不平衡"):
        build_outcome(
            volume,
            elements,
            data,
            forces,
            supports,
            volume.part_of,
            material,
            (),
            2.0,
            "ccx",
        )
    missing = read_dat_text(synthetic_dat(volume, forces, supports.held))
    del missing["S"]
    with pytest.raises(ValueError, match="缺少"):
        build_outcome(
            volume,
            elements,
            missing,
            forces,
            supports,
            volume.part_of,
            material,
            (),
            2.0,
            "ccx",
        )