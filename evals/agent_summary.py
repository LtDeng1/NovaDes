# -*- coding: utf-8 -*-
"""Human/machine reports for a closed-loop agent eval run."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .agent_metrics import metrics, summarize
from .agent_report import _dump, compact_sample


def _failure_entry(sample: dict[str, Any]) -> dict[str, Any]:
    evaluation = sample.get("final_evaluation") or {}
    acceptance = evaluation.get("acceptance") or {}
    extra = []
    if evaluation.get("error"):
        extra.append(str(evaluation["error"]))
    if evaluation.get("version_ok") is False:
        extra.append("最终脚本与成功渲染的模型版本不一致")
    if (evaluation.get("deep") or {}).get("ok") is False:
        extra.append("几何深度检查未通过")
    export_check = sample.get("export_check") or {}
    if export_check and not export_check.get("ok"):
        stage = str(export_check.get("stage") or "export")
        details = [
            str(item)
            for item in (export_check.get("acceptance") or {}).get("failures") or []
        ]
        compare = export_check.get("compare") or {}
        if compare and not compare.get("ok", True):
            details.append("导出复测的包围盒/体积/实体数与当前模型不一致")
        if export_check.get("error"):
            details.append(str(export_check["error"]))
        exported = export_check.get("export") or {}
        if exported.get("error"):
            details.append(str(exported["error"]))
        extra.append(
            "导出复测失败（{}）：{}".format(
                stage, "；".join(details) or "文件未通过独立复测"
            )
        )
    reason = "；".join(
        [str(item) for item in acceptance.get("failures") or []]
        + [
            str(item.get("objects") or "clearance")
            for item in evaluation.get("clearances") or []
            if not item.get("passed")
        ]
        + extra
    ).strip("；")
    folder = str(sample.get("artifact_dir") or "")
    return {
        "case": sample.get("case"),
        "category": sample.get("category"),
        "model": sample.get("model"),
        "seed": sample.get("seed"),
        "artifact_dir": folder,
        "reason": reason or "模型未产出可验收几何",
        "attempts": [
            {
                "kind": item.get("kind"),
                "status": item.get("status"),
                "tool_steps": item.get("tool_steps"),
            }
            for item in sample.get("attempts") or []
        ],
        "final_evaluation": evaluation,
        "replay": str(Path(folder) / "replay.json") if folder else "",
    }


def format_summary(report: dict[str, Any]) -> str:
    summary = report["summary"]["overall"]
    meta = report.get("meta") or {}
    lines = [
        "真实闭环 Agent 评测：{}".format(meta.get("started_at") or ""),
        "模型：{} | 种子：{} | 案例：{}".format(
            "、".join(meta.get("models") or []),
            "、".join(str(seed) for seed in meta.get("seeds") or []),
            meta.get("case_count", 0),
        ),
        "样本 {}（执行 {}，跳过 {}）".format(
            summary["samples"], summary["executed"], summary["skipped"]
        ),
        "首次通过率（非强制取消样本）{:.2f}%（{}/{}） | 最终通过率 {:.2f}%（{}/{}）".format(
            summary["first_pass_rate"], summary["first_pass"],
            summary["first_pass_evaluable"],
            summary["final_pass_rate"], summary["passed"], summary["executed"],
        ),
        "修复后通过率 {:.2f}%（{}/{} 个实际重试样本）".format(
            summary["repaired_pass_rate"], summary["repaired_pass"],
            summary["repair_attempted"],
        ),
        "每样本平均工具步数 {} | token {} | 耗时 {} ms".format(
            summary["mean_tool_steps"], summary["mean_tokens"],
            summary["mean_duration_ms"],
        ),
        "取消触发 {} 次，恢复成功 {:.2f}%".format(
            summary["cancel_triggered"], summary["cancel_recovery_rate"]
        ),
    ]
    for name, item in (report["summary"].get("by_case") or {}).items():
        first_text = (
            "{:6.2f}%".format(item["first_pass_rate"])
            if item["first_pass_evaluable"]
            else "   —  "
        )
        lines.append(
            "  case {:<24} 首过 {} 终过 {:>6.2f}% 步数 {}".format(
                name, first_text, item["final_pass_rate"],
                item["mean_tool_steps"],
            )
        )
    lines.append("失败样本 {} 个；报告：{}".format(
        len(report.get("failures") or []), meta.get("output") or ""
    ))
    return "\n".join(lines)


def write_report(
    root: str | Path,
    samples: list[dict[str, Any]],
    meta: dict[str, Any],
) -> dict[str, Any]:
    root = Path(root)
    failures = [
        _failure_entry(item)
        for item in samples
        if not item.get("skipped") and not item.get("passed")
    ]
    report = {
        "meta": meta,
        "summary": summarize(samples),
        "failures": failures,
        "samples": [compact_sample(item) for item in samples],
    }
    _dump(root / "report.json", report)
    _dump(root / "failures.json", {"meta": meta, "failures": failures})
    (root / "summary.txt").write_text(format_summary(report), encoding="utf-8")
    return report


__all__ = ["format_summary", "metrics", "summarize", "write_report"]