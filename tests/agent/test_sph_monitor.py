# -*- coding: utf-8 -*-
"""Log judging: the flag beats the exit code (Fortran error stop exits 0)."""
from __future__ import annotations

from cq_editor.agent.sph.monitor import (
    judge_run,
    judge_validate,
    log_tail,
    parse_progress,
)


def test_normal_termination_with_zero_exit_passes():
    verdict = judge_run("step= 1 dt= 1e-5 time= 1e-5\nNormal Termination!\n", 0)
    assert verdict["ok"] and verdict["status"] == "passed"


def test_nonzero_exit_crashes_even_with_the_flag():
    verdict = judge_run("Normal Termination!", 1)
    assert not verdict["ok"] and verdict["status"] == "crashed"


def test_zero_exit_without_the_flag_fails():
    verdict = judge_run("step= 1 dt= 1e-5 time= 1e-5\n", 0)
    assert not verdict["ok"] and verdict["status"] == "failed"
    assert "Normal Termination" in verdict["reason"]


def test_error_patterns_fail_even_with_the_flag():
    for pattern in (
        "*** Error ***", ">>> Error", "Non Numeric Field",
        "ERROR STOP", "End of record", "Fortran runtime error",
    ):
        verdict = judge_run(pattern + "\nNormal Termination!", 0)
        assert not verdict["ok"], pattern
        assert verdict["status"] == "failed"


def test_validate_gate_requires_the_snapshot_flag():
    assert judge_validate("model_snapshot=1\ndimension=2\nntotal=2027", 0)["ok"]
    assert not judge_validate("Data Reading Finish!", 0)["ok"]
    assert not judge_validate("model_snapshot=1", 2)["ok"]
    assert not judge_validate("*** Error ***\nmodel_snapshot=1", 0)["ok"]


def test_progress_picks_the_last_line():
    text = (
        "step= 100 dt= 1e-5 time= 1e-3 --> 33.33% complete!\n"
        "step= 200 dt= 2e-5 time= 2e-3\n"
    )
    progress = parse_progress(text)
    assert progress["step"] == 200
    assert progress["time"] == 2e-3
    assert progress["percent"] is None


def test_progress_reads_the_completion_percent():
    text = "step= 9013 dt= 2.3e-5 time= 2.8801E-01 --> 90.00% complete!\n"
    progress = parse_progress(text)
    assert progress["step"] == 9013
    assert progress["percent"] == 90.0


def test_progress_of_empty_log_is_none():
    assert parse_progress("") is None
    assert parse_progress("no progress here") is None


def test_log_tail_is_bounded():
    assert len(log_tail("x" * 10_000)) == 4_000