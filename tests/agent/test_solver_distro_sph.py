# -*- coding: utf-8 -*-
"""An src2 plugin may name the WSL distribution its ``sph`` runs in.

``resolve_distro`` must return the distribution of the binary ``find_sph``
selects, and adding it must not move any candidate in the chain.
"""
from __future__ import annotations

import pytest

from cq_editor.agent.sph import discovery


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("NOVADES_SPH", "NOVADES_SPH_ROOT", "NOVADES_SPH_WSL_DISTRO", "MY_SPH"):
        monkeypatch.delenv(name, raising=False)


def _binary(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"elf")
    return str(path)


def _src2(root, variants=(("cpu", "single"),)):
    """A src2 tree with only the given ``backend/precision`` builds."""
    for backend, precision in variants:
        _binary(root / "release" / backend / precision / "sph")
    return str(root)


def _plugins(*roots):
    return tuple(
        {"runtime": "wsl", "solver_root": str(root), "wsl_distro": name}
        for name, root in roots
    )


def test_distro_is_the_one_of_the_binary_that_exists(tmp_path):
    plugins = _plugins(("Debian", tmp_path / "empty"), ("Fedora", tmp_path / "built"))
    _src2(tmp_path / "built")
    # ``empty`` offers nothing that exists, so ``Fedora``'s binary is chosen.
    assert discovery.resolve_distro(plugins) == "Fedora"


def test_first_existing_plugin_wins(tmp_path):
    plugins = _plugins(("Debian", tmp_path / "a"), ("Fedora", tmp_path / "b"))
    _src2(tmp_path / "a")
    _src2(tmp_path / "b")
    assert discovery.resolve_distro(plugins) == "Debian"


def test_plugin_distro_wins_over_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVADES_SPH_WSL_DISTRO", "Ubuntu")
    _src2(tmp_path)
    assert discovery.resolve_distro(_plugins(("Fedora", tmp_path))) == "Fedora"


def test_plugin_without_a_distro_keeps_the_environment_one(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVADES_SPH_WSL_DISTRO", "Ubuntu")
    _src2(tmp_path)
    plugins = ({"runtime": "wsl", "solver_root": str(tmp_path)},)
    assert discovery.resolve_distro(plugins) == "Ubuntu"


def test_no_solver_reports_the_default_distro(tmp_path):
    assert discovery.resolve_distro(_plugins(("Fedora", tmp_path))) == ""


def test_distro_follows_the_requested_variant(tmp_path):
    """``cpu/single`` and ``mpi/double`` are different binaries."""
    plugins = _plugins(("Fedora", tmp_path))
    _src2(tmp_path, (("mpi", "double"),))
    assert discovery.resolve_distro(plugins, "mpi", "double") == "Fedora"
    assert discovery.resolve_distro(plugins, "cpu", "single") == ""


def test_explicit_argument_wins_over_every_plugin_binary(tmp_path):
    plugins = _plugins(("Fedora", tmp_path / "plugin"))
    _src2(tmp_path / "plugin")
    explicit = _binary(tmp_path / "explicit" / "sph")
    assert discovery.find_sph(explicit, plugins) == str(
        (tmp_path / "explicit" / "sph").resolve()
    )


def test_candidate_order_is_unchanged_by_tracking_the_distro(tmp_path, monkeypatch):
    """Which solver runs depends on this order; the refactor must not move
    a candidate.  Each case removes the earlier winner and expects the next."""
    explicit = _binary(tmp_path / "explicit" / "sph")
    from_env = _binary(tmp_path / "env-var" / "sph")
    monkeypatch.setenv("MY_SPH", str(from_env))
    plugin_root = _src2(tmp_path / "plugin-root")
    env_root = _src2(tmp_path / "env-root")
    plugins = (
        {"env_var": "MY_SPH", "solver_root": plugin_root, "wsl_distro": "Debian"},
        )
    monkeypatch.setenv("NOVADES_SPH_ROOT", env_root)

    def chosen():
        return discovery.find_sph(str(explicit), plugins)

    assert chosen() == str((tmp_path / "explicit" / "sph").resolve())
    (tmp_path / "explicit" / "sph").unlink()
    # Then the plugin's env var, the environment root, the plugin root, and
    # the trailing env-root entry, all de-duplicated.
    assert chosen() == str((tmp_path / "env-var" / "sph").resolve())
    (tmp_path / "env-var" / "sph").unlink()
    assert chosen() == str((tmp_path / "env-root" / "release" / "cpu" / "single" / "sph").resolve())


def test_resolve_distro_passes_the_plugin_config_the_host_builds(tmp_path):
    """The config the host hands over is ``PluginRecord.solver_config()``,
    so the field has to survive that conversion."""
    import json

    from cq_editor.plugins import PluginStore

    market = tmp_path / "market"
    (market / "src2").mkdir(parents=True)
    manifest = {
        "id": "src2", "name": "src2", "kind": "sph_solver", "api_version": 1,
        "runtime": "wsl", "solver_root": _src2(tmp_path / "src2"),
        "wsl_distro": "Fedora",
    }
    (market / "src2" / "plugin.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    store = PluginStore(tmp_path / "plugins.json")
    store.add_source(str(market))
    record = next(item for item in store.plugins if item.name == "src2")
    store.install(record.plugin_id)
    config = record.solver_config()
    assert discovery.resolve_distro([config]) == "Fedora"
