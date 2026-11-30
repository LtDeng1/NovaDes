# -*- coding: utf-8 -*-
"""A CalculiX plugin may name the WSL distribution its ``ccx`` runs in."""
from __future__ import annotations

import subprocess

import pytest

from cq_editor.agent.fea import calculix, wsl_calculix

CCX = {"runtime": "wsl", "executable": "ccx"}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("NOVADES_CCX", "NOVADES_CCX_WSL_DISTRO"):
        monkeypatch.delenv(name, raising=False)


def _probes(monkeypatch, found=("ccx",)):
    seen = []

    def run(argv, **kwargs):
        seen.append(argv)
        ok = argv[-1] in found
        return subprocess.CompletedProcess(
            argv, 0 if ok else 1, "/usr/bin/ccx\n" if ok else "", ""
        )

    monkeypatch.setattr(wsl_calculix.subprocess, "run", run)
    return seen


def _distro_of(argv):
    return argv[2] if len(argv) > 2 and argv[1] == "-d" else ""


def test_plugin_distro_reaches_the_probe_and_the_solver(monkeypatch):
    probes = _probes(monkeypatch)
    solver = calculix.find_solver(plugins=({**CCX, "wsl_distro": "Debian"},))
    assert isinstance(solver, wsl_calculix.WslCalculix)
    assert solver.distro == "Debian"
    assert _distro_of(probes[0]) == "Debian"


def test_plugin_distro_wins_over_the_environment(monkeypatch):
    probes = _probes(monkeypatch)
    monkeypatch.setenv("NOVADES_CCX_WSL_DISTRO", "Ubuntu")
    solver = calculix.find_solver(plugins=({**CCX, "wsl_distro": "Debian"},))
    assert solver.distro == "Debian"
    assert _distro_of(probes[0]) == "Debian"


def test_plugin_without_a_distro_keeps_the_environment_one(monkeypatch):
    probes = _probes(monkeypatch)
    monkeypatch.setenv("NOVADES_CCX_WSL_DISTRO", "Ubuntu")
    solver = calculix.find_solver(plugins=(CCX,))
    assert solver.distro == "Ubuntu"
    assert _distro_of(probes[0]) == "Ubuntu"


def test_each_candidate_is_probed_in_its_own_plugins_distro(monkeypatch):
    probes = _probes(monkeypatch, found=("ccx-launch",))
    solver = calculix.find_solver(plugins=(
        {**CCX, "wsl_distro": "Debian"},
        {"runtime": "wsl", "executable": "ccx-launch", "wsl_distro": "Fedora"},
    ))
    assert isinstance(solver, wsl_calculix.WslCalculix)
    assert solver.distro == "Fedora"
    assert [_distro_of(argv) for argv in probes] == ["Debian", "Fedora"]


def test_explicit_argument_does_not_take_the_plugins_distro(monkeypatch, tmp_path):
    """An explicit argument is not the plugin's binary; the plugin's
    distribution must not be applied to it."""
    probes = _probes(monkeypatch, found=())
    monkeypatch.setenv("NOVADES_CCX_WSL_DISTRO", "Ubuntu")
    native = tmp_path / "ccx.exe"
    native.write_bytes(b"mz")
    solver = calculix.find_solver(
        str(native), ({**CCX, "wsl_distro": "Debian"},)
    )
    assert solver == str(native.resolve())
    assert probes == []


def test_env_var_override_of_a_plugin_uses_that_plugins_distro(monkeypatch):
    """``NOVADES_CCX`` on a plugin re-points the same plugin, so the
    distribution it names still applies."""
    probes = _probes(monkeypatch, found=("ccx-launch",))
    monkeypatch.setenv("MY_CCX", "ccx-launch")
    solver = calculix.find_solver(plugins=(
        {**CCX, "env_var": "MY_CCX", "wsl_distro": "Debian"},
    ))
    assert solver.distro == "Debian"
    assert _distro_of(probes[0]) == "Debian"
