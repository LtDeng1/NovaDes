# -*- coding: utf-8 -*-
"""Face fixtures, rollers, traction, pressure and body loads."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.fea.loads import GRAVITY_MM_S2, nodal_forces
from cq_editor.agent.fea.study import Fixture, Load
from cq_editor.agent.fea.supports import check_held, supports_of, unheld_motions
from fea_support import TinyFaces as _Faces
from fea_support import face_ref as _ref
from fea_support import tet_mesh as _mesh


def test_a_fixed_face_holds_every_boundary_dof_and_all_rigid_modes():
    volume = _mesh()
    supports = supports_of(
        volume,
        [Fixture((_ref(0),), "fixed")],
        _Faces(),
    )

    assert len(supports.held) == 18
    assert unheld_motions(volume, supports) == 0
    check_held(volume, supports)
    assert np.asarray(supports.per_fixture[0]).tolist() == sorted(
        dof
        for node in (0, 1, 2, 4, 5, 7)
        for dof in (3 * node, 3 * node + 1, 3 * node + 2)
    )


def test_a_single_roller_face_leaves_rigid_modes_and_is_rejected():
    volume = _mesh()
    supports = supports_of(
        volume,
        [Fixture((_ref(0),), "roller")],
        _Faces(),
    )

    assert supports.rollers is True
    assert unheld_motions(volume, supports) == 3
    with pytest.raises(ValueError, match="刚体运动"):
        check_held(volume, supports)


def test_a_fixture_without_boundary_triangles_is_rejected():
    volume = _mesh()
    with pytest.raises(ValueError, match="没有三角形"):
        supports_of(volume, [Fixture((_ref(4),), "fixed")], _Faces())


def test_an_oblique_roller_gets_a_local_frame_per_node():
    volume = _mesh()
    supports = supports_of(
        volume,
        [Fixture((_ref(2),), "roller")],
        _Faces(),
    )

    assert supports.rollers is True
    assert len(supports.held) == 6
    assert sorted(supports.frames) == [1, 2, 3, 7, 8, 9]
    assert all(frame.shape == (3, 3) for frame in supports.frames.values())
    assert np.allclose(np.linalg.det(np.stack(list(supports.frames.values()))), 1.0)
    assert len(supports.per_fixture[0]) == 18


def test_a_force_is_distributed_over_the_face_with_the_requested_total():
    volume = _mesh()
    forces = nodal_forces(
        volume,
        [Load((_ref(0),), "force", vector=(0.0, 0.0, -3.0))],
        _Faces(),
        np.zeros(1),
    )

    assert np.allclose(forces.sum(axis=0), [0.0, 0.0, -3.0])
    # A uniform traction on a quadratic triangle lumps to the three midside nodes.
    assert np.flatnonzero(np.abs(forces).sum(axis=1) > 1e-12).tolist() == [4, 5, 7]
    assert np.allclose(forces[[4, 5, 7]], [[0.0, 0.0, -1.0]] * 3)
    with pytest.raises(ValueError, match="没有三角形"):
        nodal_forces(
            volume,
            [Load((_ref(4),), "force", vector=(1.0, 0.0, 0.0))],
            _Faces(),
            np.zeros(1),
        )
    with pytest.raises(ValueError, match="面引用"):
        nodal_forces(
            volume,
            [Load(("object:tet/face:99",), "force", vector=(1.0, 0.0, 0.0))],
            _Faces(),
            np.zeros(1),
        )


def test_pressure_pushes_into_the_surface():
    volume = _mesh()
    forces = nodal_forces(
        volume,
        [Load((_ref(0),), "pressure", pressure=10.0)],
        _Faces(),
        np.zeros(1),
    )

    assert np.allclose(forces.sum(axis=0), [0.0, 0.0, 5.0])
    assert np.all(forces[:, 2] >= 0.0)


def test_gravity_and_acceleration_scale_with_mass_and_flip_sign():
    volume = _mesh()
    density = np.array([2.0])
    weight = 2.0 * (1.0 / 6.0) * GRAVITY_MM_S2
    gravity = nodal_forces(
        volume,
        [Load((), "gravity", vector=(0.0, 0.0, -1.0), body=True)],
        _Faces(),
        density,
    )
    acceleration = nodal_forces(
        volume,
        [Load((), "acceleration", vector=(0.0, 0.0, -1.0), body=True)],
        _Faces(),
        density,
    )

    assert gravity.sum(axis=0)[2] == pytest.approx(-weight)
    assert acceleration.sum(axis=0)[2] == pytest.approx(weight)
    with pytest.raises(ValueError, match="密度"):
        nodal_forces(
            volume,
            [Load((), "gravity", vector=(0.0, 0.0, -1.0), body=True)],
            _Faces(),
            np.zeros(1),
        )