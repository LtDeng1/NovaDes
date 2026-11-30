# -*- coding: utf-8 -*-
"""Tolerance-based acceptance checking on top of geometry inspection."""
from __future__ import annotations

import json
from typing import Any

from ..acceptance import evaluate_acceptance, parse_criteria, summarize_acceptance
from ..acceptance_kinds import kind_of
from ..acceptance_measure import measure_for_acceptance
from ..design_constraints import normalize
from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..model_version import version_note
from .acceptance_schema import PARAMETERS
from .base import BaseTool
from .policies import INSPECT


def _resolve_parameters(criteria: Any, stored: Any) -> tuple[Any, list[str]]:
    if not isinstance(criteria, list):
        return criteria, []
    saved = normalize(stored)
    dimensions = saved["dimensions"]
    factors = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "inch": 25.4}
    resolved = []
    errors = []
    linear = ("size", "object_size", "hole_diameter", "wall_thickness")
    for criterion in criteria:
        if not isinstance(criterion, dict) or "parameter" not in criterion:
            resolved.append(criterion)
            continue
        parameter = criterion["parameter"]
        scope = str(criterion.get("scope") or "").strip()
        object_name = str(criterion.get("object") or "").strip()
        if scope and object_name and scope.casefold() != object_name.casefold():
            errors.append(
                "设计参数的 scope 与 object 不一致：{}（scope={}，object={}）".format(
                    parameter, scope, object_name
                )
            )
            continue
        target = object_name or scope
        kind = kind_of(criterion.get("kind") or criterion.get("type"))
        candidates = [
            item for item in dimensions if item["label"] == parameter
        ]
        if target:
            matches = [
                item for item in candidates
                if str(item.get("scope") or "").casefold() == target.casefold()
            ]
            if not matches:
                matches = [item for item in candidates if not item.get("scope")]
        else:
            matches = [item for item in candidates if not item.get("scope")]
        if len(matches) != 1 or kind not in linear:
            errors.append("设计参数无法唯一匹配到线性尺寸：{}".format(parameter))
            continue
        item = matches[0]
        factor = factors.get(item["unit"] or saved["units"] or "mm")
        if factor is None:
            errors.append("设计参数必须使用长度单位：{}".format(parameter))
            continue
        values = {
            key: value for key, value in criterion.items()
            if key not in ("parameter", "scope", "object", "value", "tolerance", "tol")
        }
        values["kind"] = kind
        if target:
            if kind == "size":
                values["kind"] = "object_size"
            values["object"] = target
        saved_tolerance = str(item.get("tolerance") or "").strip()
        raw_tolerance = criterion.get("tolerance", criterion.get("tol"))
        try:
            parameter_value = float(item["value"]) * factor
            origin = {
                "parameter": parameter,
                "scope": scope,
                "object": target,
                "parameter_value": parameter_value,
            }
            if saved_tolerance:
                values["tolerance"] = float(saved_tolerance) * factor
                origin["parameter_tolerance"] = values["tolerance"]
                origin["tolerance_source"] = "parameter"
            elif raw_tolerance is not None:
                values["tolerance"] = raw_tolerance
                origin["tolerance_source"] = "criterion"
            else:
                origin["tolerance_source"] = "default"
            values["value"] = parameter_value
            values["origin"] = origin
        except (TypeError, ValueError):
            errors.append("设计参数必须是单个数值：{}".format(parameter))
            continue
        resolved.append(values)
    return resolved, errors


def _measurement(
    ctx: ToolContext,
    data: dict[str, Any],
    criteria: list[dict[str, Any]],
    names: list[str] | None,
) -> dict[str, Any] | None:
    wall = any(item["kind"] == "wall_thickness" for item in criteria)
    pairs = [item["between"] for item in criteria if item["kind"] == "clearance"]
    wall_targets = [
        str(item["object"]) for item in criteria
        if item["kind"] == "wall_thickness" and item.get("object")
    ]
    if not wall and not pairs:
        return None
    service = getattr(ctx, "service", None)
    method = getattr(service, "measure_acceptance", None)
    if callable(method):
        return method(
            ctx.cad, names, ctx.meta, wall, pairs, ctx.cancel, wall_targets
        )
    prepared = None
    if callable(getattr(ctx.cad, "geometry_input", None)):
        prepared = ctx.cad.geometry_input(names, ctx.meta)
    if not isinstance(prepared, dict) or prepared.get("ok") is False:
        return None
    return measure_for_acceptance(
        prepared.get("items") or [], wall, pairs, ctx.cancel, wall_targets
    )


def _merge_measurement(
    data: dict[str, Any], measured: dict[str, Any]
) -> None:
    if measured.get("totals"):
        data.setdefault("totals", {}).update(measured["totals"])
    data["assembly"] = measured.get("assembly") or {"pairs": []}
    data["measurement_errors"] = measured.get("errors") or []


class CheckAcceptanceTool(BaseTool):
    spec = ToolSpec(
        name="check_acceptance",
        description=(
            "把用户提出的验收要求转成带容差的检查项并核对当前模型，返回逐项"
            "通过/未通过/未检查和任务级摘要。criteria 每项：kind=size 比较总体尺寸"
            "（需 axis）；object_size 用 object 名称比较该对象三轴尺寸；"
            "center_offset 用 between+axes 比较两个对象的包围盒中心偏移；"
            "hole_diameter 核对孔径/数量/通盲/深度/中心/孔距；"
            "hole_position 用 positions 核对孔位；hole_spacing 核对任意两孔中心距；"
            "wall_thickness 核对采样最小壁厚（mode=exact/min）；clearance 用 "
            "between=[A,B] 核对装配间隙或干涉体积（mode=gap/overlap）；"
            "再加 axis=x/y/z 与 direction=positive/negative 时比较有向间隙"
            "（positive 表示 B 位于 A 的正方向一侧）；"
            "feature_preserved 用 baseline 核对参数修改后孔数/孔径/圆柱半径/实体数"
            "等特征保持；solid_count/object_count/volume/area/valid 比较数量与整体量。"
            "可用 parameter 引用设计参数表；scope/object 同时绑定目标零件，"
            "两者不一致时拒绝解析，带目标零件的 size 会按该零件的 "
            "object_size 验收。参数表公差"
            "优先于调用方，调用方公差优先于默认值；目标零件不存在时返回"
            "未检查。返回项带 origin，说明参数、目标零件与公差来源。"
            "未检查项不会算通过；返回的 summary.text "
            "是可直接转述给用户的任务级验收摘要。"
        ),
        parameters=PARAMETERS,
        risk=ToolRisk.READ,
        **INSPECT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        raw, errors = _resolve_parameters(
            arguments.get("criteria"), (ctx.meta or {}).get("design_constraints")
        )
        criteria, invalid = parse_criteria(raw)
        if not errors:
            errors = invalid
        if errors:
            return _result(
                {
                    "ok": False,
                    "error": "invalid_criteria",
                    "message": "验收条件无效：" + "；".join(errors),
                },
                is_error=True,
            )
        names = arguments.get("names") or None
        service = getattr(ctx, "service", None)
        method = getattr(service, "inspect_geometry", None)
        if callable(method):
            data = method(ctx.cad, names, ctx.meta, ctx.cancel)
        else:
            data = ctx.cad.inspect_geometry(names, ctx.meta)
        if data.get("ok") is False:
            return _result(data, is_error=True, cancelled=bool(data.get("cancelled")))
        measured = _measurement(ctx, data, criteria, names)
        if isinstance(measured, dict):
            if measured.get("cancelled"):
                return _result(measured, is_error=True, cancelled=True)
            if measured.get("ok") is not False:
                _merge_measurement(data, measured)
        acceptance = evaluate_acceptance(data, criteria)
        summary = summarize_acceptance(
            acceptance,
            (ctx.meta or {}).get("design_constraints"),
            single_part=(
                not names
                and len(data.get("objects") or []) == 1
                and (data.get("totals") or {}).get("solid_count") == 1
            ),
        )
        version = data.get("model_version")
        payload: dict[str, Any] = {
            "ok": bool(acceptance["ok"] and summary["complete"]),
            "acceptance": acceptance,
            "summary": summary,
            "totals": data.get("totals"),
            "truncated": bool(data.get("truncated")),
        }
        if isinstance(version, dict):
            payload["model_version"] = version
            payload["model_version_note"] = version_note(version)
            payload["stale_model"] = bool(
                version.get("model_revision")
                and not version.get("model_current")
            )
        if isinstance(version, dict) and not version.get("model_current"):
            payload["ok"] = False
            payload["error"] = "model_stale" if payload["stale_model"] else "model_unverified"
        elif payload["truncated"]:
            payload["ok"] = False
            payload["error"] = "geometry_report_truncated"
        elif not payload["ok"]:
            payload["error"] = (
                "acceptance_incomplete"
                if summary["unchecked"]
                else "acceptance_failed"
            )
            payload["message"] = summary["text"] + "。" + summary["note"]
        recorder = getattr(ctx.cad, "record_acceptance", None)
        if callable(recorder):
            try:
                recorder(payload)
            except Exception:  # noqa: BLE001 - UI status is best-effort
                pass
        return _result(payload, is_error=not payload["ok"])


def _result(
    payload: Any, is_error: bool = False, cancelled: bool = False
) -> ToolResult:
    return ToolResult(
        call_id="",
        name="",
        content=json.dumps(payload, ensure_ascii=False, default=str),
        is_error=is_error,
        cancelled=cancelled,
    )


def acceptance_tools() -> list[BaseTool]:
    return [CheckAcceptanceTool()]


__all__ = ["CheckAcceptanceTool", "acceptance_tools"]
