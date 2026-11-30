# -*- coding: utf-8 -*-
"""Stable face references, C3D10 conversion and the netgen smoke test."""
from __future__ import annotations

import numpy as np
import pytest
from build123d import Box

from cq_editor.agent.fea.c3d10 import (
    C3D10_EDGES,
    C3D10_POINTS,
    NETGEN_EDGES,
    c3d10_elements,
    jacobians,
    straighten_inverted,
)
from cq_editor.agent.fea.faces import FaceTable
from cq_editor.agent.fea import netgen_mesh
from cq_editor.agent.fea.netgen_mesh import (
    MeshError,
    mesh_part,
    netgen_available,
)


def _single_tet():
    nodes = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    mids = [(nodes[i] + nodes[j]) / 2.0 for i, j in NETGEN_EDGES]
    return np.vstack([nodes, np.array(mids)])


def test_face_table_uses_the_documents_stable_references():
    items = [{"name": "beam", "shape": Box(60, 20, 10)}]
    faces = FaceTable(items)

    assert [item.ref for item in faces.by_id.values()] == [
        "object:beam/face:{}".format(index) for index in range(1, 7)
    ]
    assert sorted(round(item.area) for item in faces.by_id.values()) == [
        200,
        200,
        600,
        600,
        1200,
        1200,
    ]
    first = faces.resolve("object:beam/face:1")
    assert faces.resolve("beam/face:1") is first
    assert faces.resolve("object:beam/face:1") is first
    assert faces.by_ref["beam/face:1"] is first
    assert first.object_ref == "object:beam"
    assert first.object_name == "beam"
    assert first.surface == "PLANE"
    with pytest.raises(ValueError, match="面引用"):
        faces.resolve("object:beam/face:99")


def test_face_table_exposes_object_lookup():
    faces = FaceTable(
        [
            {"name": "a", "shape": Box(10, 10, 10)},
            {"name": "b", "shape": Box(10, 10, 10)},
        ]
    )

    assert faces.resolve_object("a")["ref"] == "object:a"
    assert faces.resolve_object("object:b")["name"] == "b"
    with pytest.raises(ValueError, match="未找到零件"):
        faces.resolve_object("c")


def test_face_table_resolves_bare_face_only_for_a_single_object():
    single = FaceTable([{"name": "a", "shape": Box(10, 10, 10)}])
    assert single.resolve("face:3").ref == "object:a/face:3"
    many = FaceTable(
        [
            {"name": "a", "shape": Box(10, 10, 10)},
            {"name": "b", "shape": Box(10, 10, 10)},
        ]
    )
    with pytest.raises(ValueError, match="面引用"):
        many.resolve("face:3")


def test_c3d10_conversion_keeps_a_positive_jacobian():
    nodes = _single_tet()
    tets = np.arange(10, dtype=np.int64)[None, :]
    converted = c3d10_elements(nodes, tets)

    assert converted.shape == (1, 10)
    assert converted[0, :4].tolist() == [0, 1, 2, 3]
    for k, (i, j) in enumerate(C3D10_EDGES, start=4):
        expected = (nodes[i] + nodes[j]) / 2.0
        assert np.allclose(nodes[converted[0, k]], expected)
    values = jacobians(nodes[converted], C3D10_EDGES, C3D10_POINTS)
    assert np.allclose(values, 1.0)


def test_c3d10_conversion_turns_a_negative_tet():
    nodes = _single_tet()
    # Swap netgen corners 1 and 2, including their mid-edge nodes.
    mapping = {0: 0, 1: 2, 2: 1, 3: 3}
    order = [mapping[i] for i in (0, 1, 2, 3)]
    for i, j in NETGEN_EDGES:
        a, b = mapping[i], mapping[j]
        order.append(4 + next(
            n for n, edge in enumerate(NETGEN_EDGES)
            if set(edge) == {a, b}
        ))
    tets = np.asarray([order], dtype=np.int64)
    converted = c3d10_elements(nodes, tets)
    values = jacobians(nodes[converted], C3D10_EDGES, C3D10_POINTS)

    assert np.all(values > 0)
    assert converted[0, :4].tolist() == [0, 1, 2, 3]


def test_straighten_pushes_a_bad_mid_node_back_to_the_midpoint():
    nodes = _single_tet()
    nodes[4] = [10.0, 0.0, 0.0]
    tets = np.arange(10, dtype=np.int64)[None, :]
    changed = straighten_inverted(nodes, tets)

    assert changed == 1
    assert np.allclose(nodes[4], [0.5, 0.0, 0.0])
    values = jacobians(
        nodes[c3d10_elements(nodes, tets)], C3D10_EDGES, C3D10_POINTS
    )
    assert np.all(values > 0)


def test_a_frozen_app_needs_an_explicit_netgen_python(monkeypatch):
    monkeypatch.delenv("NOVADES_NETGEN_PYTHON", raising=False)
    monkeypatch.setattr(netgen_mesh.sys, "frozen", True, raising=False)
    with pytest.raises(MeshError, match="NOVADES_NETGEN_PYTHON"):
        netgen_mesh._python_executable()
    monkeypatch.setenv("NOVADES_NETGEN_PYTHON", "C:/Python313/python.exe")
    assert netgen_mesh._python_executable() == "C:/Python313/python.exe"


@pytest.mark.skipif(not netgen_available(), reason="netgen is not installed")
def test_netgen_refuses_an_empty_face_set():
    with pytest.raises(MeshError, match="没有可用的面"):
        mesh_part(Box(10, 10, 10), [], 2.0)


@pytest.mark.skipif(not netgen_available(), reason="netgen is not installed")
def test_netgen_meshes_a_box_with_c3d10_and_all_six_faces():
    shape = Box(60, 20, 10)
    faces = FaceTable([{"name": "beam", "shape": shape}])
    volume = mesh_part(shape, list(faces.by_id.values()), 10.0, timeout=120)

    assert volume.node_count > 0
    assert volume.element_count > 0
    assert volume.tets.shape[1] == 10
    assert volume.boundary.shape[1] == 6
    assert set(np.unique(volume.boundary_face).tolist()) == set(faces.by_id)
    assert set(volume.faces) == set(faces.by_id)
    assert volume.domains == 1
    assert volume.part_names == ()
    assert volume.face_ref(0) == "object:beam/face:1"
    converted = c3d10_elements(volume.nodes, volume.tets)
    values = jacobians(
        volume.nodes[converted], C3D10_EDGES, C3D10_POINTS
    )
    assert np.all(values > 0)