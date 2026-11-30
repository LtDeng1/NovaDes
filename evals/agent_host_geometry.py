# -*- coding: utf-8 -*-
"""Geometry and independent-acceptance half of the eval CAD host.

Split from :mod:`agent_host` to keep both modules under the line limit.  The
methods read the imported BREP shapes and never consult anything the model or
the agent tools claimed.
"""
from __future__ import annotations

from typing import Any

from cq_editor.agent.acceptance import evaluate_acceptance, parse_criteria
from cq_editor.agent.exact_report import check_objects
from cq_editor.agent.geometry import describe_objects

from .runner import measure_clearances


class HostGeometryMixin:
    def geometry_input(
        self,
        names: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        items = list(self.items)
        if not items:
            return {
                "ok": False,
                "error": "no_objects",
                "message": "没有可检查的对象；请先成功运行脚本。",
                "model_version": self.model_version(),
            }
        wanted = [str(name).strip().lower() for name in names or [] if str(name).strip()]
        if wanted:
            items = [
                item
                for item in items
                if any(token in item["name"].lower() for token in wanted)
            ]
            if not items:
                return {
                    "ok": False,
                    "error": "object_not_found",
                    "message": "没有匹配的对象。",
                    "available": [item["name"] for item in self.items],
                }
        return {"ok": True, "items": items, "model_version": self.model_version()}

    def inspect_geometry(
        self,
        names: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        prepared = self.geometry_input(names, meta)
        if prepared.get("ok") is False:
            return prepared
        result = describe_objects(prepared.get("items") or [])
        result["ok"] = True
        result["model_version"] = prepared.get("model_version")
        return result

    def measure(
        self,
        checks: list[dict[str, Any]],
        clearances: list[dict[str, Any]] | None = None,
        deep: bool = True,
    ) -> dict[str, Any]:
        """Independent evaluation of the final model, never the agent's claim."""
        if not self.items:
            return {
                "ok": False,
                "error": "no_geometry",
                "message": "没有成功渲染的模型。",
                "acceptance": {"ok": False, "total": 0, "passed": 0, "failed": 0},
                "clearances": [],
                "deep": None,
                "model_version": self.model_version(),
            }
        report = describe_objects(self.items)
        criteria, parse_errors = parse_criteria(checks or [])
        if parse_errors:
            return {
                "ok": False,
                "error": "invalid_checks: " + "；".join(parse_errors),
                "acceptance": {"ok": False},
                "clearances": [],
                "deep": None,
                "model_version": self.model_version(),
            }
        acceptance = evaluate_acceptance(report, criteria)
        measured = measure_clearances(self.items, clearances or [])
        version = self.model_version()
        # The BREP belongs to the last successful run.  If the script changed
        # afterwards, that geometry no longer represents the final script and
        # must not be reported as a pass.
        version_ok = bool(version.get("version_verified")) and bool(
            version.get("model_current")
        )
        deep_report = check_objects(self.items, ["sound", "topology"]) if deep else None
        deep_ok = True
        if deep_report is not None:
            deep_ok = not (
                deep_report["summary"]["unsound"]
                or deep_report["summary"]["topology_error_count"]
            )
        ok = (
            acceptance.get("ok") is True
            and version_ok
            and deep_ok
            and all(item["passed"] for item in measured)
            and not report.get("truncated")
        )
        return {
            "ok": ok,
            "acceptance": acceptance,
            "clearances": measured,
            "deep": {
                "ok": deep_ok,
                "summary": deep_report["summary"] if deep_report else None,
            },
            "version_ok": version_ok,
            "totals": report["totals"],
            "model_version": version,
        }


__all__ = ["HostGeometryMixin"]