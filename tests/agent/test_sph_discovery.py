# -*- coding: utf-8 -*-
"""Binary discovery chain and the --capabilities contract parsing."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph import discovery
from cq_editor.agent.sph.common import SphError


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    discovery.clear_capability_cache()


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"elf")
    return path


def test_no_candidates_returns_empty():
    assert discovery.find_sph() == ""


def test_explicit_binary_wins(tmp_path, monkeypatch):
    explicit = _touch(tmp_path / "my-sph")
    _touch(tmp_path / "release" / "cpu" / "single" / "sph")
    monkeypatch.setenv("NOVADES_SPH_ROOT", str(tmp_path))
    assert discovery.find_sph(str(explicit)) == str(explicit.resolve())


def test_env_binary_then_root_layout(tmp_path, monkeypatch):
    binary = _touch(tmp_path / "bin" / "sph")
    monkeypatch.setenv("NOVADES_SPH", str(binary))
    assert discovery.find_sph() == str(binary.resolve())
    monkeypatch.delenv("NOVADES_SPH")
    root_binary = _touch(tmp_path / "release" / "cpu" / "double" / "sph")
    monkeypatch.setenv("NOVADES_SPH_ROOT", str(tmp_path))
    assert discovery.find_sph(precision="double") == str(root_binary.resolve())
    assert discovery.find_sph(precision="single") == ""


def test_plugin_env_var_wins_over_executable(tmp_path, monkeypatch):
    from_env = _touch(tmp_path / "env-sph")
    monkeypatch.setenv("MY_SPH", str(from_env))
    plugins = [{"env_var": "MY_SPH", "executable": str(tmp_path / "declared-sph")}]
    assert discovery.find_sph(plugins=plugins) == str(from_env.resolve())


def test_invalid_backend_or_precision_is_refused():
    with pytest.raises(SphError, match="backend"):
        discovery.find_sph(backend="quantum")
    with pytest.raises(SphError, match="precision"):
        discovery.find_sph(precision="quad")


def test_capabilities_parse_key_value_lines():
    caps = discovery.parse_capabilities(
        "solver=sph_src2\nprecision=single\n# comment\n\nno equals here\n"
        "query_flags=--capabilities --validate-only --explain\n"
    )
    assert caps["solver"] == "sph_src2"
    assert caps["precision"] == "single"
    assert "--validate-only" in caps["query_flags"]
    assert len(caps) == 3


def test_probe_caches_by_path_and_mtime(tmp_path, monkeypatch):
    binary = _touch(tmp_path / "sph")
    calls = []

    class _Result:
        returncode = 0
        stdout = "solver=sph_src2\nprecision=single\n"
        stderr = ""

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return _Result()

    monkeypatch.setattr(discovery.subprocess, "run", fake_run)
    first = discovery.probe_capabilities(binary)
    second = discovery.probe_capabilities(binary)
    assert first == second == {"solver": "sph_src2", "precision": "single"}
    assert len(calls) == 1
    assert calls[0][0] == "wsl.exe"
    assert "--capabilities" in calls[0]


def test_probe_failure_is_user_facing(tmp_path, monkeypatch):
    binary = _touch(tmp_path / "sph")

    class _Result:
        returncode = 1
        stdout = ""
        stderr = "boom"

    monkeypatch.setattr(
        discovery.subprocess, "run", lambda *a, **k: _Result()
    )
    with pytest.raises(SphError, match="能力探测失败"):
        discovery.probe_capabilities(binary)