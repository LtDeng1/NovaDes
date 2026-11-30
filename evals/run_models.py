# -*- coding: utf-8 -*-
"""CLI for the headless model corpus.

Usage::

    python -m evals.run_models
    python -m evals.run_models --deep --filter bracket
    python -m evals.run_models --json > eval-report.json

Exit code 0 means every selected model ran and passed its criteria.
"""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import suppress
from pathlib import Path
from typing import Sequence

from .runner import load_manifest, run_model

HERE = Path(__file__).resolve().parent


def _failure_reason(result: dict) -> str:
    if result.get("error"):
        return str(result["error"])
    failures = (result.get("acceptance") or {}).get("failures") or []
    if failures:
        details = [
            item.get("detail") if isinstance(item, dict) else item
            for item in failures
        ]
        return "；".join(str(detail) for detail in details)
    if result.get("import_errors"):
        return "；".join(result["import_errors"])
    deep = result.get("deep") or {}
    summary = deep.get("summary") or {}
    if summary.get("unsound"):
        return "布尔检查不通过：" + "，".join(summary["unsound"])
    if summary.get("topology_error_count"):
        return "拓扑错误 {} 个".format(summary["topology_error_count"])
    return "未通过"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="无头运行模型语料并核对验收条件。"
    )
    parser.add_argument(
        "--manifest", default=str(HERE / "models.json"), help="语料清单"
    )
    parser.add_argument(
        "--models-dir", default="", help="模型脚本目录，默认清单旁的 models/"
    )
    parser.add_argument("--filter", default="", help="按名称/文件名筛选")
    parser.add_argument("--deep", action="store_true", help="附加布尔与拓扑检查")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--json", action="store_true", help="输出 JSON 报告")
    args = parser.parse_args(argv)

    if args.json:
        with suppress(Exception):
            sys.stdout.reconfigure(encoding="utf-8")

    manifest_path = Path(args.manifest).expanduser().resolve()
    try:
        models = load_manifest(manifest_path)
    except (OSError, ValueError) as exc:
        print("读取清单失败：{}".format(exc), file=sys.stderr)
        return 2
    models_dir = Path(args.models_dir) if args.models_dir else manifest_path.parent / "models"
    if args.filter:
        needle = args.filter.casefold()
        models = [
            item
            for item in models
            if needle
            in "{} {}".format(item.get("name") or "", item.get("file") or "").casefold()
        ]
    if not models:
        print("没有匹配的模型。", file=sys.stderr)
        return 2

    results = []
    for model in models:
        label = str(model.get("name") or model.get("file") or "?")
        if not args.json:
            print("运行 {} ...".format(label), flush=True)
        result = run_model(
            model,
            models_dir,
            deep=args.deep,
            timeout=args.timeout,
        )
        result["name"] = label
        results.append(result)
        if not args.json:
            status = "通过" if result.get("ok") else "失败"
            print(
                "  {}  {} ms".format(status, result.get("duration_ms")),
                flush=True,
            )
            if not result.get("ok"):
                print("  原因：{}".format(_failure_reason(result)), flush=True)

    passed = sum(1 for item in results if item.get("ok"))
    summary = {
        "ok": passed == len(results),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "models": results,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(
            "结果：{}/{} 通过".format(passed, len(results)),
            flush=True,
        )
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())