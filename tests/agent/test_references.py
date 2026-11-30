# -*- coding: utf-8 -*-
"""Stable object and face references (P3)."""
from __future__ import annotations

import json
from types import SimpleNamespace

from build123d import Box

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.references import (
    face_references,
    object_fingerprint,
    object_references,
    resolve_face,
)
from cq_editor.agent.tools.references import ListReferencesTool


def test_object_fingerprint_is_stable_and_content_based():
    first = object_fingerprint(Box(10, 20, 30))
    second = object_fingerprint(Box(10, 20, 30))
    other = object_fingerprint(Box(10, 20, 31))

    assert first == second
    assert first != other
    assert len(first) == 12


def test_face_references_are_sorted_and_stable():
    box = Box(10, 20, 30)
    first, total, truncated = face_references(box, "object:box")
    second, _, _ = face_references(box, "object:box")

    assert total == 6
    assert truncated is False
    assert [ref.ref for ref in first] == [
        "object:box/face:{}".format(index) for index in range(1, 7)
    ]
    assert [ref.fingerprint for ref in first] == [
        ref.fingerprint for ref in second
    ]
    assert len({ref.fingerprint for ref in first}) == 6
    assert all(ref.surface == "PLANE" for ref in first)


def test_duplicate_object_names_get_distinct_refs():
    box = Box(1, 1, 1)
    refs = object_references(
        [
            {"name": "part", "shape": box},
            {"name": "part", "shape": box},
            {"name": "零件", "shape": box},
        ],
        max_faces=2,
    )

    assert [ref.ref for ref in refs] == [
        "object:part",
        "object:part#2",
        "object:%E9%9B%B6%E4%BB%B6",
    ]
    assert refs[0].face_count == 6
    assert len(refs[0].faces) == 2
    assert refs[0].faces_truncated is True
    assert refs[0].as_dict()["faces"][0]["ref"] == "object:part/face:1"


def test_resolve_face_by_fingerprint_index_and_nearest():
    box = Box(10, 20, 30)
    refs, _, _ = face_references(box, "object:box")

    exact = resolve_face(box, refs[2])
    assert exact["method"] == "fingerprint"
    assert exact["face"] is not None
    assert exact["reference"]["ref"] == refs[2].ref

    by_index = resolve_face(
        box,
        {"index": 1, "surface": refs[0].surface, "area": refs[0].area},
    )
    assert by_index["method"] == "index"

    payload = refs[-1].as_dict()
    payload.pop("fingerprint")
    payload.pop("index")
    payload["centroid"] = [payload["centroid"][0] + 0.05] + payload["centroid"][1:]
    nearest = resolve_face(box, payload)
    assert nearest["method"] == "nearest"
    assert nearest["score"] < 0.25

    assert resolve_face(
        box, {"surface": "CYLINDER", "area": 1.0, "centroid": [0, 0, 0]}
    ) is None


def test_list_references_tool_returns_faces_and_honours_the_cap():
    box = Box(10, 20, 30)

    class Host:
        def geometry_input(self, names, meta):
            return {
                "ok": True,
                "items": [{"name": "box", "type": "Part", "shape": box}],
                "model_version": {"script_revision": "rev"},
            }

    context = ToolContext(Host(), "D:/ws")
    result = ListReferencesTool().run({"max_faces": 3}, context)
    data = json.loads(result.content)

    assert result.is_error is False
    assert data["ok"] is True
    assert data["model_version"]["script_revision"] == "rev"
    entry = data["objects"][0]
    assert entry["ref"] == "object:box"
    assert entry["face_count"] == 6
    assert len(entry["faces"]) == 3
    assert entry["faces_truncated"] is True


def test_list_references_tool_can_omit_faces():
    box = Box(1, 1, 1)

    class Host:
        def geometry_input(self, names, meta):
            return {"ok": True, "items": [{"name": "box", "shape": box}]}

    data = json.loads(
        ListReferencesTool()
        .run({"faces": False}, ToolContext(Host(), "D:/ws"))
        .content
    )
    assert "faces" not in data["objects"][0]
    assert data["objects"][0]["face_count"] == 6

def test_distinct_names_do_not_collide_after_encoding():
    box = Box(1, 1, 1)
    names = ["plate a", "plate_a", "底板", "盖板", "part#2", "part", "part"]
    refs = object_references([{"name": name, "shape": box} for name in names], 0)
    assert len({ref.ref for ref in refs}) == len(names)


def test_explicit_object_id_survives_rename():
    first = object_references([{"name": "base", "object_id": "p-1", "shape": Box(1, 2, 3)}])
    second = object_references([{"name": "base renamed", "object_id": "p-1", "shape": Box(2, 2, 3)}])
    assert first[0].ref == second[0].ref == "object:id:p-1"
