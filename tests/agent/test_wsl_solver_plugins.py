"""Contracts between the plugin store, tool entry points and WSL solvers."""

import json
import subprocess
from types import SimpleNamespace

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.fea import calculix, wsl_calculix
from cq_editor.agent.sph.discovery import find_sph
from cq_editor.agent.tools import sph, sph_jobs
from cq_editor.agent.wsl import wsl_path
from cq_editor.plugins import PluginStore
from cq_editor.widgets.ai_cad_host_plugins import SolverPluginMixin


def _source(tmp_path, manifest):
    """Registers a one-plugin local source; returns the store and its id."""
    market = tmp_path / "market" / manifest["id"]
    market.mkdir(parents=True)
    (market / "plugin.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    store = PluginStore(tmp_path / "plugins.json")
    store.add_source(str(tmp_path / "market"))
    return store, "mkt_1.{}".format(manifest["id"])


def test_sph_solver_plugin_resolves_variant_for_both_tools(tmp_path, monkeypatch):
    monkeypatch.delenv("NOVADES_SPH", raising=False)
    monkeypatch.setenv("NOVADES_SPH_ROOT", str(tmp_path / "src2"))
    selected = tmp_path / "src2" / "release" / "mpi" / "double" / "sph"
    selected.parent.mkdir(parents=True)
    selected.touch()
    store, plugin_id = _source(tmp_path, {
        "id": "src2", "name": "src2", "kind": "sph_solver", "api_version": 1,
        "runtime": "wsl", "solver_root": str(tmp_path / "src2"),
    })
    host = SolverPluginMixin()
    host.window = SimpleNamespace(plugin_store=store)
    ctx = ToolContext(cad=host, workspace_root=str(tmp_path))
    options = {"backend": "mpi", "precision": "double"}

    def fake_run(passed, *args, **kwargs):
        plugins = passed.get("plugin_solvers") or ()
        assert all(plugin["runtime"] == "wsl" for plugin in plugins)
        return {"ok": True, "binary": find_sph(
            plugins=plugins, backend=passed["backend"], precision=passed["precision"]
        ) if plugins else ""}

    monkeypatch.setattr(sph, "analyze_sph", fake_run)
    monkeypatch.setattr(sph_jobs, "get_manager", lambda root: SimpleNamespace(start=fake_run))
    for enabled in (False, True, False):
        if enabled:
            assert store.install(plugin_id)
        elif store.get(plugin_id).installed:
            assert store.set_enabled(plugin_id, False)
        for tool in (sph.RunSphTool(), sph_jobs.StartSphJobTool()):
            assert json.loads(tool.run(options, ctx).content)["binary"] == (
                str(selected.resolve()) if enabled else ""
            )


def test_calculix_wsl_plugin_probes_and_runs_in_the_deck_directory(tmp_path, monkeypatch):
    store, plugin_id = _source(tmp_path, {
        "id": "ccx", "name": "CalculiX", "kind": "fea_solver", "api_version": 1,
        "runtime": "wsl", "executable": "ccx", "env_var": "NOVADES_CCX",
    })
    assert store.install(plugin_id)
    monkeypatch.delenv("NOVADES_CCX", raising=False)
    monkeypatch.setenv("NOVADES_CCX_WSL_DISTRO", "Ubuntu")
    probes = []
    launches = []
    deck = tmp_path / "project with spaces" / "beam.inp"
    deck.parent.mkdir()
    deck.touch()

    def probe(argv, **kwargs):
        probes.append(argv)
        return subprocess.CompletedProcess(argv, 0, "/usr/bin/ccx\n", "")

    class FakeProcess:
        returncode = 0

        def __init__(self, command, **kwargs):
            launches.append(command)
            deck.with_suffix(".dat").write_text("displacements\n1 0 0 .001\n", encoding="utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def communicate(self, timeout):
            return "", ""

    monkeypatch.setattr(wsl_calculix.subprocess, "run", probe)
    monkeypatch.setattr(wsl_calculix.subprocess, "Popen", FakeProcess)
    solver = calculix.find_solver(plugins=[record.solver_config() for record in store.fea_solvers()])
    assert isinstance(solver, wsl_calculix.WslCalculix)
    assert probes[0][:3] == ["wsl.exe", "-d", "Ubuntu"]
    assert probes[0][-1] == "ccx"
    result = calculix.run_deck(solver, deck)
    assert result["ok"] and result["max_displacement_mm"] == 0.001
    assert launches[0][:6] == ["wsl.exe", "-d", "Ubuntu", "--cd", wsl_path(deck.parent), "--exec"]
    assert launches[0][-3:] == ["/usr/bin/ccx", "-i", "beam"]
    assert store.set_enabled(plugin_id, False)
    assert store.fea_solvers() == []


def test_enabled_wsl_adapter_does_not_fall_back_to_native_path(monkeypatch):
    monkeypatch.delenv("NOVADES_CCX", raising=False)
    monkeypatch.setattr(
        calculix, "find_wsl_calculix", lambda candidate, distro="": None
    )
    monkeypatch.setattr(calculix.shutil, "which", lambda command: "native-ccx")
    assert not calculix.find_solver(plugins=({"runtime": "wsl", "executable": "ccx"},))
    assert calculix.find_solver() == "native-ccx"
