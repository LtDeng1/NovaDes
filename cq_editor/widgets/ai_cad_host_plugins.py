# -*- coding: utf-8 -*-
"""Snapshot the enabled solver adapters for the CAD tool runners."""
from __future__ import annotations

from typing import Any


class SolverPluginMixin:
    def fea_solver_plugins(self) -> list[dict[str, Any]]:
        return self._solver_plugins("fea_solvers")

    def sph_solver_plugins(self) -> list[dict[str, Any]]:
        return self._solver_plugins("sph_solvers")

    def _solver_plugins(self, query: str) -> list[dict[str, Any]]:
        store = getattr(self.window, "plugin_store", None)
        if store is None:
            return []
        try:
            records = getattr(store, query)()
        except Exception:  # noqa: BLE001 - a bad plugin must not break FEA
            return []
        return [record.solver_config() for record in records]


__all__ = ["SolverPluginMixin"]
