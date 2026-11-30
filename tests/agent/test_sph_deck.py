# -*- coding: utf-8 -*-
"""Dam deck generation, config.ini contract and study validation."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.deck import (
    DamStudy,
    generate_dam_deck,
    parse_dam_study,
    write_case_dir,
)


def test_config_ini_is_two_quoted_lines(tmp_path):
    directory = write_case_dir(tmp_path / "case", "%dimension\n2\n%end\n")
    config = (directory / "config.ini").read_text(encoding="utf-8")
    assert config == "'./input/'\n'case.in'\n"
    assert (directory / "input" / "case.in").is_file()


def test_case_name_rejects_dots_and_spaces(tmp_path):
    with pytest.raises(SphError, match="点号或空格"):
        write_case_dir(tmp_path / "c", "x", case_name="my.case.in")
    with pytest.raises(SphError, match="点号或空格"):
        write_case_dir(tmp_path / "c", "x", case_name="my case.in")


def test_default_deck_reproduces_the_verified_example():
    deck = generate_dam_deck(parse_dam_study({}))
    assert "%dimension\n2\n" in deck
    assert "%control_termination\n0.3, 0.006\n" in deck
    assert "%energy_history\n1, 20, 0, 0\n" in deck
    assert "$mat_water\n1, 1000, 0.001\n" in deck
    assert "$eos_tait\n1, 7, 40\n" in deck
    assert "%rigid_wall_mode\n2, 3, 2.0\n" in deck
    assert deck.rstrip().endswith("%end")
    assert "point,1250\n" in deck
    particle_lines = [
        line for line in deck.splitlines()
        if line.strip() and line.split()[0].isdigit() and len(line.split()) == 9
    ]
    assert len(particle_lines) == 1250
    first = particle_lines[0].split()
    assert first[0] == "1" and first[1] == "1"
    assert float(first[2]) == pytest.approx(1000 * 0.00584 ** 2, rel=1e-9)
    assert float(first[3]) == pytest.approx(0.5 * 0.00584, rel=1e-9)
    assert float(first[4]) == pytest.approx(0.5 * 0.00584, rel=1e-9)
    last = particle_lines[-1].split()
    assert last[0] == "1250"
    assert float(last[3]) == pytest.approx(24.5 * 0.00584, rel=1e-9)
    assert float(last[4]) == pytest.approx(49.5 * 0.00584, rel=1e-9)


def test_custom_spacing_changes_mass_and_count():
    study = parse_dam_study({"spacing_m": 0.01, "nx": 10, "ny": 20})
    assert study.particle_count == 200
    assert study.particle_mass == pytest.approx(0.1, rel=1e-9)
    deck = generate_dam_deck(study)
    assert "point,200\n" in deck
    assert "%maxn\n9000\n" in deck


def test_maxn_grows_with_particle_count():
    study = DamStudy(spacing_m=0.002, nx=150, ny=150)
    deck = generate_dam_deck(study)
    assert "%maxn\n{}\n".format(2 * 22500 + 1000) in deck


@pytest.mark.parametrize(
    "raw,match",
    [
        ({"unknown": 1}, "未知字段"),
        ({"nx": 1}, "不小于 2"),
        ({"spacing_m": 0}, "正的有限数值"),
        ({"spacing_m": 0.02, "nx": 25}, "超出固定水箱"),
        ({"end_time_s": 0.1, "output_interval_s": 0.2}, "不能大于"),
        ({"gravity_y": 9.81}, "负的有限数值"),
        ({"rho": "abc"}, "必须是数值"),
    ],
)
def test_study_validation_names_the_field(raw, match):
    with pytest.raises(ValueError, match=match):
        parse_dam_study(raw)


def test_study_rejects_non_object():
    with pytest.raises(ValueError, match="必须是对象"):
        parse_dam_study([1, 2])