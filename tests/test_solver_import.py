# -*- coding: utf-8 -*-
"""The 「导入本地求解器」 flow: manifest, source, install, same-family state.

Every test uses a store under ``tmp_path`` and a temporary home; nothing here
touches the real ``~/.novades``.
"""
import json
from pathlib import Path

import pytest

from cq_editor.agent.fea import calculix
from cq_editor.agent.sph import discovery
from cq_editor.plugins import PluginStore
from cq_editor.plugins import solver_import as imp
from solver_import_fixtures import install_other_family

CCX = {"runtime": "wsl", "executable": "ccx-launch", "distro": "Ubuntu"}
# The wizard registers the sph binary itself.  ``solver_root`` remains valid
# in hand-written manifests and is covered by the same-family fixtures.
SRC2 = {"runtime": "wsl", "executable": "D:/solvers/src2/release/cpu/single/sph"}


def _store(tmp_path, others=False):
    store = PluginStore(tmp_path / "state" / "plugins.json")
    if others:
        install_other_family(store, tmp_path)
    return store


def _imported(store):
    return [r for r in store.plugins if r.source_name == "本地求解器"]


# ------------------------------------------------------------- manifest
def test_manifest_names_the_solver_and_its_distribution(tmp_path):
    manifest = imp.build_manifest("calculix", {**CCX, "name": "实验室的 ccx", "version": "2.22"})
    assert manifest["id"] == "calculix"
    assert manifest["kind"] == "fea_solver"
    assert manifest["runtime"] == "wsl"
    assert manifest["executable"] == "ccx-launch"
    assert manifest["wsl_distro"] == "Ubuntu"
    assert manifest["env_var"] == "NOVADES_CCX"
    assert (manifest["name"], manifest["version"]) == ("实验室的 ccx", "2.22")


def test_manifest_defaults_the_name_version_and_executable(tmp_path):
    manifest = imp.build_manifest("calculix", {"runtime": "wsl"})
    assert manifest["name"] == "CalculiX"
    assert manifest["version"] == "本地版本"
    assert manifest["executable"] == "ccx"
    assert "wsl_distro" not in manifest


def test_src2_manifest_names_the_sph_executable(tmp_path):
    manifest = imp.build_manifest("sph", SRC2)
    assert manifest["kind"] == "sph_solver"
    assert manifest["executable"] == SRC2["executable"]
    assert manifest["env_var"] == "NOVADES_SPH"
    # The wizard no longer writes a root; the chosen binary is the plugin.
    assert "solver_root" not in manifest


@pytest.mark.parametrize("kind, fields, reason", [
    ("openfoam", {}, "未知的求解器类型"),
    ("calculix", {"runtime": "wsl", "executable": "C:/x/ccx.exe"}, "不能用 .exe"),
    ("calculix", {"runtime": "native", "executable": "/usr/bin/ccx"}, "盘符开头"),
    ("sph", {"runtime": "wsl"}, "sph 可执行文件"),
    # A native src2 record would never be a usable solver (see below).
    ("sph", {"runtime": "native", "executable": "D:/x/sph"}, "必须是 WSL"),
])
def test_the_form_is_refused_with_a_reason(kind, fields, reason):
    with pytest.raises(imp.SolverImportError, match=reason):
        imp.build_manifest(kind, fields)


def test_a_native_src2_record_would_silently_not_be_a_solver():
    """Why the wizard refuses 「本机」 for src2."""
    from cq_editor.plugins import PluginRecord

    record = PluginRecord(plugin_id="x.sph", name="sph", kind="sph_solver",
                          api_version=1, runtime="native", executable="D:/x/sph")
    assert record.solver_compatible is False


# ---------------------------------------------------------------- import
def test_import_writes_the_manifest_and_enables_the_plugin(tmp_path):
    store = _store(tmp_path)
    out = imp.import_solver(store, "calculix", CCX, home=tmp_path)
    folder = tmp_path / ".novades" / "solvers" / "calculix"
    assert out["folder"] == folder
    written = json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
    assert written["executable"] == "ccx-launch"
    record = store.get(out["record"].plugin_id)
    assert record.installed and record.enabled
    assert record.solver_config()["wsl_distro"] == "Ubuntu"
    assert [s.name for s in store.sources] == ["本地求解器"]


def test_second_import_into_the_same_folder_is_seen(tmp_path):
    """``add_source`` returns an already-registered folder without rescanning
    it, so the manifest written for a second solver used to be invisible."""
    store = _store(tmp_path)
    imp.import_solver(store, "calculix", CCX, home=tmp_path)
    out = imp.import_solver(store, "sph", SRC2, home=tmp_path)
    assert store.get(out["record"].plugin_id).installed
    assert sorted(r.plugin_id.split(".")[1] for r in _imported(store)) == ["calculix", "sph"]


def test_reimport_updates_the_one_plugin_instead_of_adding_one(tmp_path):
    store = _store(tmp_path)
    first = imp.import_solver(store, "calculix", CCX, home=tmp_path)
    second = imp.import_solver(
        store, "calculix", {**CCX, "name": "实验室的 ccx"}, home=tmp_path
    )
    assert first["record"].plugin_id == second["record"].plugin_id
    assert [r.name for r in _imported(store)] == ["实验室的 ccx"]


def test_import_can_disable_the_other_plugins_of_the_same_family(tmp_path):
    store = _store(tmp_path, others=True)
    out = imp.import_solver(store, "calculix", {**CCX, "disable_others": True}, home=tmp_path)
    assert out["disabled"] == ["其它 CalculiX"]
    assert [r.plugin_id for r in store.fea_solvers()] == [out["record"].plugin_id]
    # The other family is left alone.
    assert [r.plugin_id for r in store.sph_solvers()] == ["mkt_1.sph"]


def test_import_without_the_flag_leaves_the_other_plugins_enabled(tmp_path):
    store = _store(tmp_path, others=True)
    out = imp.import_solver(store, "calculix", CCX, home=tmp_path)
    assert sorted(r.plugin_id for r in store.fea_solvers()) == [
        "mkt_1.calculix", out["record"].plugin_id,
    ]


def test_state_survives_reopening_the_store(tmp_path):
    store = _store(tmp_path)
    imp.import_solver(store, "sph", SRC2, home=tmp_path)
    again = PluginStore(store.path)
    record = again.get("mkt_1.sph")
    assert record in again.sph_solvers()
    assert record.solver_config()["executable"] == SRC2["executable"]


def test_default_root_follows_the_plugin_state_file(monkeypatch, tmp_path):
    """The solvers sit beside the file that registers them, whichever file
    ``NOVADES_PLUGINS_PATH`` names; an explicit home still wins."""
    monkeypatch.setenv("NOVADES_PLUGINS_PATH", str(tmp_path / "elsewhere" / "plugins.json"))
    assert imp.default_root() == tmp_path / "elsewhere" / "solvers"
    assert imp.default_root(str(tmp_path)) == tmp_path / ".novades" / "solvers"

    monkeypatch.delenv("NOVADES_PLUGINS_PATH")
    assert imp.default_root(str(tmp_path)) == tmp_path / ".novades" / "solvers"
    assert imp.default_root() == Path.home() / ".novades" / "solvers"


def test_the_imported_solver_is_the_one_discovery_finds(tmp_path, monkeypatch):
    store = _store(tmp_path)
    root = tmp_path / "src2"
    binary = root / "release" / "cpu" / "single" / "sph"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"elf")
    fields = {**SRC2, "executable": str(binary), "distro": "Ubuntu"}
    imp.import_solver(store, "sph", fields, home=tmp_path)
    monkeypatch.delenv("NOVADES_SPH_ROOT", raising=False)
    monkeypatch.delenv("NOVADES_SPH", raising=False)

    config = store.get("mkt_1.sph").solver_config()
    assert discovery.find_sph("", [config]) == str(binary.resolve())
    assert discovery.resolve_distro([config]) == "Ubuntu"


def test_calculix_discovery_uses_the_imported_distribution(tmp_path, monkeypatch):
    from cq_editor.agent.fea import wsl_calculix
    import subprocess

    seen = []

    def run(argv, **kwargs):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "/usr/bin/ccx\n", "")

    monkeypatch.setattr(wsl_calculix.subprocess, "run", run)
    monkeypatch.delenv("NOVADES_CCX", raising=False)
    store = _store(tmp_path)
    imp.import_solver(store, "calculix", CCX, home=tmp_path)

    solver = calculix.find_solver(
        "", [r.solver_config() for r in store.fea_solvers()]
    )
    assert isinstance(solver, wsl_calculix.WslCalculix)
    assert solver.distro == "Ubuntu"


def test_an_unchangeable_folder_reports_failure(tmp_path, monkeypatch):
    store = _store(tmp_path)

    def refuse(self, *args, **kwargs):
        raise PermissionError("read-only")

    monkeypatch.setattr(imp.Path, "mkdir", refuse)
    with pytest.raises(imp.SolverImportError, match="无法写入插件清单"):
        imp.import_solver(store, "calculix", CCX, home=tmp_path)
    assert _imported(store) == []
