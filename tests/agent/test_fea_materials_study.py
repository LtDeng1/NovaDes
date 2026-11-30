# -*- coding: utf-8 -*-
"""Material library and full-part study parsing."""
from __future__ import annotations

import json

import pytest

from cq_editor.agent.fea.materials import (
    library_path,
    load_library,
    material_from_spec,
)
from cq_editor.agent.fea.study import parse_study
from cq_editor.agent.fea.study_io import study_value


def test_material_library_ships_common_engineering_materials():
    books = load_library()
    steel = material_from_spec("steel", books)

    assert library_path().is_file()
    assert steel.name == "Structural steel"
    assert steel.E == pytest.approx(210_000.0)
    assert steel.yield_strength == pytest.approx(235.0)
    assert steel.density == pytest.approx(7.85e-9)
    assert steel.source == "library"
    assert material_from_spec("aluminum", books).E == pytest.approx(68_900.0)
    assert material_from_spec("aluminum 6061-t6", books).id == "aluminum"


def test_material_accepts_a_custom_object_and_defaults_density():
    custom = material_from_spec(
        {
            "id": "custom",
            "name": "Custom alloy",
            "E_MPa": 70_000,
            "nu": 0.33,
            "yield_MPa": 280,
        }
    )

    assert custom.E == pytest.approx(70_000.0)
    assert custom.density == 0.0
    assert custom.source == "study"
    assert custom.as_dict()["yield_MPa"] == pytest.approx(280.0)


@pytest.mark.parametrize(
    "spec, message",
    [
        ("missing", "材料库中没有"),
        ({"name": "unobtainium"}, "自定义 material"),
        ({"E_MPa": 1, "nu": 0.3}, "缺少字段"),
        ({"E_MPa": 1, "nu": 0.6, "yield_MPa": 1}, "nu"),
        ({"E_MPa": -1, "nu": 0.3, "yield_MPa": 1}, "E_MPa"),
        (
            {"E_MPa": 1, "nu": 0.3, "yield_MPa": 1, "density_t_per_mm3": -1},
            "density",
        ),
        ({"E_MPa": 1, "nu": 0.3, "yield_MPa": 1, "extra": 1}, "未知字段"),
        (42, "material"),
    ],
)
def test_material_rejects_invalid_input(spec, message):
    with pytest.raises(ValueError, match=message):
        material_from_spec(spec)


def _study(**extra):
    value = {
        "fixtures": [{"faces": ["object:beam/face:1"], "type": "fixed"}],
        "loads": [
            {"faces": ["object:beam/face:2"], "type": "force", "vector_N": [0, 0, -10]}
        ],
        "mesh": {"size_mm": 5},
        "material": "steel",
    }
    value.update(extra)
    return value


def test_study_parses_fixtures_loads_materials_and_checks():
    study = parse_study(
        _study(
            loads=[
                {"faces": ["object:beam/face:2"], "type": "force", "vector_N": [1, 0, 0]},
                {"faces": "object:beam/face:3", "type": "pressure", "pressure_MPa": 2},
                {"type": "gravity", "vector_g": [0, 0, -1]},
                {"type": "acceleration", "vector_g": [0, 1, 0]},
            ],
            parts={"object:beam": {"E_MPa": 1000, "nu": 0.3, "yield_MPa": 50}},
            margin=2.5,
            contact_tolerance_mm=0.2,
            checks=[
                {"kind": "stress", "label": "Static stress"},
                {
                    "kind": "displacement",
                    "limit_mm": 0.5,
                    "faces": ["object:beam/face:2"],
                },
            ],
        )
    )

    assert study.fixtures[0].type == "fixed"
    assert study.loads[0].vector == (1.0, 0.0, 0.0)
    assert study.loads[1].pressure == pytest.approx(2.0)
    assert study.loads[2].body is True and study.loads[2].faces == ()
    assert study.loads[3].vector == (0.0, 1.0, 0.0)
    assert study.part_materials["object:beam"].E == pytest.approx(1000.0)
    assert study.mesh_size_mm == pytest.approx(5.0)
    assert study.margin == pytest.approx(2.5)
    assert study.contact_tolerance_mm == pytest.approx(0.2)
    assert [item["kind"] for item in study.checks] == ["stress", "displacement"]
    assert study.as_dict()["loads"][1]["pressure_MPa"] == pytest.approx(2.0)


def test_study_accepts_json_text_and_a_file(tmp_path):
    payload = _study()
    text = parse_study(json.dumps(payload))
    target = tmp_path / "study.json"
    target.write_text(json.dumps(payload), encoding="utf-8")
    from_file = parse_study(str(target))

    assert text.mesh_size_mm == from_file.mesh_size_mm == pytest.approx(5.0)
    assert text.material.id == from_file.material.id == "steel"


@pytest.mark.parametrize(
    "value, message",
    [
        ({}, "fixtures"),
        (_study(loads=[]), "loads"),
        (_study(extra=1), "未知字段"),
        (_study(margin=0.5), "margin"),
        (_study(mesh={"size_mm": 0}), "size_mm"),
        (_study(fixtures=[{"faces": ["f"], "type": "pin"}]), "fixed 或 roller"),
        (
            _study(loads=[{"faces": ["f"], "type": "force", "pressure_MPa": 1}]),
            "未知字段",
        ),
        (
            _study(loads=[{"type": "gravity", "vector_g": [0, 0, 0]}]),
            "不能为零",
        ),
        (
            _study(loads=[{"faces": ["f"], "type": "force", "vector_N": [0, 0, 0]}]),
            "不能为零",
        ),
        (
            _study(connections=[{"between": ["a", "a"], "faces_a": ["f"], "faces_b": ["f"]}]),
            "不同零件",
        ),
        (
            _study(connections=[{"between": ["a", "b"], "type": "contact"}]),
            "bonded",
        ),
        (_study(checks=[{"kind": "stress"}, {"kind": "stress"}]), "最多"),
    ],
)
def test_study_rejects_invalid_input(value, message):
    with pytest.raises(ValueError, match=message):
        parse_study(value)


def test_study_requires_a_name_only_material_to_exist():
    with pytest.raises(ValueError, match="材料库中没有"):
        parse_study(_study(material="unobtainium"))


def test_study_value_resolves_workspace_files_and_rejects_outside_paths(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    inside = root / "study.json"
    inside.write_text("{}", encoding="utf-8")
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")

    text = ' {"fixtures": []}'
    assert study_value(text, root) is text
    assert study_value("study.json", root) == inside.resolve()
    assert study_value(str(inside), root) == inside.resolve()
    assert study_value("missing.json", root) == "missing.json"
    with pytest.raises(ValueError, match="工作区"):
        study_value(str(outside), root)