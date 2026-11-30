# -*- coding: utf-8 -*-
"""Checkpoint discovery and %start restart-card rewriting (unit)."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.deck import generate_dam_deck, parse_dam_study, write_case_dir
from cq_editor.agent.sph.restart import (
    apply_restart,
    enable_checkpoints,
    last_checkpoint,
    last_mpi_checkpoint,
)


def _case(tmp_path):
    case_dir = tmp_path / "case"
    write_case_dir(case_dir, generate_dam_deck(parse_dam_study({})))
    return case_dir


def _start_line(case_dir):
    text = (case_dir / "input" / "case.in").read_text(encoding="utf-8")
    lines = text.splitlines()
    index = lines.index("%start")
    return lines[index + 1].strip()


def _touch_checkpoint(case_dir, step):
    output = case_dir / "case"
    output.mkdir(parents=True, exist_ok=True)
    (output / "case{:08d}.rst".format(step)).write_text("x", encoding="utf-8")


def test_new_deck_saves_checkpoints_by_default(tmp_path):
    case_dir = _case(tmp_path)
    assert _start_line(case_dir) == "0, 500, 0"


def test_last_checkpoint_none_without_files(tmp_path):
    assert last_checkpoint(_case(tmp_path), "case") is None


def test_last_checkpoint_picks_max_step(tmp_path):
    case_dir = _case(tmp_path)
    for step in (500, 1000, 100):
        _touch_checkpoint(case_dir, step)
    assert last_checkpoint(case_dir, "case") == 1000


def test_last_checkpoint_ignores_foreign_files(tmp_path):
    case_dir = _case(tmp_path)
    output = case_dir / "case"
    output.mkdir(parents=True, exist_ok=True)
    (output / "other00000500.rst").write_text("x", encoding="utf-8")
    (output / "caseABC.rst").write_text("x", encoding="utf-8")
    _touch_checkpoint(case_dir, 250)
    assert last_checkpoint(case_dir, "case") == 250


def test_enable_checkpoints_rewrites_interval(tmp_path):
    case_dir = _case(tmp_path)
    enable_checkpoints(case_dir, "case", 100)
    assert _start_line(case_dir) == "0, 100, 0"


def test_apply_restart_explicit_step(tmp_path):
    case_dir = _case(tmp_path)
    _touch_checkpoint(case_dir, 500)
    step = apply_restart(case_dir, "case", 500, 200)
    assert step == 500
    assert _start_line(case_dir) == "1, 200, 500"


def test_apply_restart_autodetects_last(tmp_path):
    case_dir = _case(tmp_path)
    _touch_checkpoint(case_dir, 500)
    _touch_checkpoint(case_dir, 1500)
    step = apply_restart(case_dir, "case", 0, 500)
    assert step == 1500
    assert _start_line(case_dir) == "1, 500, 1500"


def test_apply_restart_without_checkpoint_raises(tmp_path):
    with pytest.raises(SphError, match="检查点"):
        apply_restart(_case(tmp_path), "case", 0, 500)


def test_apply_restart_missing_start_card_raises(tmp_path):
    case_dir = tmp_path / "bare"
    (case_dir / "input").mkdir(parents=True)
    (case_dir / "input" / "case.in").write_text("%end\n", encoding="utf-8")
    _touch_checkpoint(case_dir, 500)
    with pytest.raises(SphError, match="%start"):
        apply_restart(case_dir, "case", 500, 500)


def _touch_mpi_checkpoint(case_dir, step):
    output = case_dir / "case"
    output.mkdir(parents=True, exist_ok=True)
    (output / "mpi_checkpoint_{}.manifest".format(step)).write_text("x", encoding="utf-8")
    (output / "mpi_checkpoint_{}_rank_0.bin".format(step)).write_text("x", encoding="utf-8")


def test_last_mpi_checkpoint_picks_max_manifest(tmp_path):
    case_dir = _case(tmp_path)
    for step in (5, 15, 10):
        _touch_mpi_checkpoint(case_dir, step)
    assert last_mpi_checkpoint(case_dir, "case") == 15
    assert last_checkpoint(case_dir, "case", backend="mpi") == 15


def test_mpi_checkpoint_discovery_ignores_serial_rst(tmp_path):
    case_dir = _case(tmp_path)
    _touch_checkpoint(case_dir, 900)  # serial .rst must not count for MPI
    assert last_mpi_checkpoint(case_dir, "case") is None
    _touch_mpi_checkpoint(case_dir, 20)
    assert last_mpi_checkpoint(case_dir, "case") == 20


def test_apply_restart_mpi_autodetects_manifest(tmp_path):
    case_dir = _case(tmp_path)
    _touch_mpi_checkpoint(case_dir, 15)
    step = apply_restart(case_dir, "case", 0, 5, backend="mpi")
    assert step == 15
    assert _start_line(case_dir) == "1, 5, 15"


def test_apply_restart_mpi_without_checkpoint_raises(tmp_path):
    with pytest.raises(SphError, match="mpi_checkpoint"):
        apply_restart(_case(tmp_path), "case", 0, 5, backend="mpi")