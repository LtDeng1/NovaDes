# -*- coding: utf-8 -*-
"""The WSL distribution reaches the command that launches the src2 solver.

``resolve_distro`` picks the distribution; these tests follow it through
``run_prepared_case`` into ``run_sph``, which is where it matters.
"""
from __future__ import annotations

import pytest

from cq_editor.agent.sph import discovery, pipeline


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("NOVADES_SPH", "NOVADES_SPH_ROOT", "NOVADES_SPH_WSL_DISTRO"):
        monkeypatch.delenv(name, raising=False)


def _src2(root):
    binary = root / "release" / "cpu" / "single" / "sph"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"elf")
    return str(root)


@pytest.fixture
def stubbed(monkeypatch):
    """Replaces the solver with a recorder and the judges with approvals."""
    launched = []

    def fake_run_sph(binary, case_dir, args=(), distro="", **kwargs):
        launched.append(distro)
        return {
            "returncode": 0, "log_path": "", "log_text": "ok\n",
            "stdout_tail": "ok\n", "cancelled": False, "timed_out": False,
            "seconds": 0.1,
        }

    monkeypatch.setattr(pipeline, "run_sph", fake_run_sph)
    approved = {
        "judge_validate": {"ok": True},
        "judge_run": {"ok": True, "status": "done"},
        "build_summary": {"findings": [], "checks": []},
    }
    for name, value in approved.items():
        monkeypatch.setattr(pipeline, name, lambda *a, _v=value, **k: _v)
    return launched


def _solve(tmp_path, plugins):
    binary = discovery.find_sph(plugins=plugins)
    assert binary, "the test's src2 tree must be found"
    return pipeline.run_prepared_case(
        binary, tmp_path, "case", None, {}, "cpu", "single",
        {"plugin_solvers": plugins}, tmp_path,
    )


def test_the_solve_runs_in_the_plugins_distribution(tmp_path, monkeypatch, stubbed):
    _src2(tmp_path)
    # The environment names another one: the plugin's wins.
    monkeypatch.setenv("NOVADES_SPH_WSL_DISTRO", "Ubuntu")
    plugins = ({"runtime": "wsl", "solver_root": str(tmp_path), "wsl_distro": "Fedora"},)

    result = _solve(tmp_path, plugins)

    # One validation run and one solve, both in the plugin's distribution.
    assert stubbed == ["Fedora", "Fedora"]
    assert result["ok"] and result["available"]


def test_a_plugin_without_a_distribution_uses_the_environments(tmp_path, monkeypatch, stubbed):
    _src2(tmp_path)
    monkeypatch.setenv("NOVADES_SPH_WSL_DISTRO", "Ubuntu")
    plugins = ({"runtime": "wsl", "solver_root": str(tmp_path)},)

    _solve(tmp_path, plugins)

    assert stubbed == ["Ubuntu", "Ubuntu"]


def test_no_distribution_named_anywhere_leaves_the_default(tmp_path, stubbed):
    _src2(tmp_path)
    plugins = ({"runtime": "wsl", "solver_root": str(tmp_path)},)

    _solve(tmp_path, plugins)

    # Empty means wsl.exe's default distribution.
    assert stubbed == ["", ""]
