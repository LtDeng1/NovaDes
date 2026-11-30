# -*- coding: utf-8 -*-
"""End-to-end declarative CalculiX plugin discovery (no plugin code)."""
from __future__ import annotations

import json
from types import SimpleNamespace

from build123d import Box

from cq_editor.agent.fea import analysis
from cq_editor.plugins import PluginStore
from cq_editor.widgets import ai_cad_host as host_module
from cq_editor.widgets.ai_agent_execution import CadToolService


def _solver_store(tmp_path, executable):
    market = tmp_path / "market"
    plugin_dir = market / "calculix"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "id": "calculix",
                "name": "CalculiX 求解器",
                "category": "analysis",
                "kind": "fea_solver",
                "api_version": 1,
                "executable": str(executable),
                "env_var": "NOVADES_TEST_CCX",
            }
        ),
        encoding="utf-8",
    )
    store = PluginStore(tmp_path / "plugins.json")
    store.add_source(str(market))
    record = next(item for item in store.plugins if item.name == "CalculiX 求解器")
    return store, record


def test_enabled_plugin_solver_reaches_run_fea(tmp_path, monkeypatch):
    solver = tmp_path / "fake-ccx"
    solver.write_text("", encoding="utf-8")
    store, record = _solver_store(tmp_path, solver)
    store.install(record.plugin_id)

    host = host_module.NovadesCadHost(
        SimpleNamespace(components={}, plugin_store=store)
    )
    host.geometry_input = lambda names=None, meta=None: {
        "ok": True,
        "items": [{"name": "beam", "shape": Box(100, 20, 10)}],
        "model_version": {"version_verified": False},
    }

    seen = {}

    def fake_run_deck(solver_path, deck_path, cwd=None, timeout=300.0, cancel=None):
        seen["solver"] = solver_path
        seen["deck"] = str(deck_path)
        return {
            "ok": True,
            "max_displacement_mm": 0.25,
            "max_von_mises_mpa": 100.0,
            "node_count": 20,
            "stress_samples": 8,
        }

    monkeypatch.setattr(analysis, "run_deck", fake_run_deck)
    service = CadToolService(lambda fn: fn())
    result = service.run_fea(
        host, {"part": "beam"}, {"workspace_id": str(tmp_path)}, None
    )

    assert result["ok"] is True
    assert result["available"] is True
    assert result["status"] == "passed"
    assert result["safety_factor"] == 2.35
    assert seen["solver"] == str(solver.resolve())
    assert (tmp_path / result["deck"]).is_file()


def test_disabled_plugin_does_not_offer_a_solver(tmp_path):
    solver = tmp_path / "fake-ccx"
    solver.write_text("", encoding="utf-8")
    store, record = _solver_store(tmp_path, solver)
    store.install(record.plugin_id)
    store.set_enabled(record.plugin_id, False)

    host = host_module.NovadesCadHost(
        SimpleNamespace(components={}, plugin_store=store)
    )

    assert host.fea_solver_plugins() == []