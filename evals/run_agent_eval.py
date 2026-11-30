# -*- coding: utf-8 -*-
"""Closed-loop agent capability eval CLI.

Unlike the fixed model corpus (``evals/runner.py`` + ``models.json``), this
runs the real ``AgentLoop`` and default tool registry against an isolated CAD
host, with prompts and independent acceptance criteria in separate files.
Live model calls require an explicit ``--live``.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.providers.openai_compat import OpenAICompatibleProvider

from .agent_eval import run_suite
from .agent_report import load_replay, write_sample
from .agent_suite import case_from_replay, load_suite
from .agent_summary import format_summary, write_report


class SeededProvider(OpenAICompatibleProvider):
    """Adds the eval's deterministic seed without changing provider config."""

    def __init__(self, seed: int | None):
        super().__init__()
        self.seed = seed

    def _payload(self, messages, tools, config):
        payload = super()._payload(messages, tools, config)
        if self.seed is not None:
            payload["seed"] = int(self.seed)
        return payload


def _parse_seeds(text: str) -> list[int | None]:
    value = str(text or "").strip()
    if value.casefold() in ("", "none"):
        return [None]
    seeds: list[int | None] = []
    for item in value.split(","):
        item = item.strip()
        if not item:
            continue
        seeds.append(int(item))
    return seeds or [None]


def _parse_models(text: str, fallback: str) -> list[str]:
    models = [item.strip() for item in str(text or "").split(",") if item.strip()]
    return models or ([fallback] if fallback else [])


def _replay_case(payload: dict[str, Any], path: Path) -> dict[str, Any]:
    case = case_from_replay(payload)
    base = path.resolve().parent
    assets = list(payload.get("assets") or [])
    files = list(payload.get("asset_files") or [])
    if assets and len(assets) != len(files):
        raise ValueError("replay 资产记录不完整，无法复放视觉案例")
    paths = []
    for relative in files:
        asset = (base / relative).resolve()
        asset.relative_to(base)
        if not asset.is_file():
            raise ValueError("replay 资产缺失：{}".format(relative))
        paths.append(asset)
    case["assets"] = assets
    case["asset_paths"] = paths
    return case


def _print_cases(suite: list[dict[str, Any]]) -> None:
    for case in suite:
        flags = []
        if case.get("requires_vision"):
            flags.append("vision")
        if case.get("cancel_on_tool"):
            flags.append("cancel:" + case["cancel_on_tool"])
        if case.get("turns"):
            flags.append("turns:{}".format(len(case["turns"])))
        if case.get("export"):
            flags.append("export:" + str(case["export"].get("format") or "step"))
        print(
            "{:<26} {:<22} {}".format(
                case["id"],
                case["category"],
                " ".join(flags),
            )
        )


def _plan(models: list[str], seeds: list[int | None], suite: list[dict[str, Any]]):
    total = len(models) * len(suite) * len(seeds)
    print(
        "真实闭环评测计划：{} 模型 × {} 案例 × {} 种子 = {} 样本".format(
            len(models), len(suite), len(seeds), total
        )
    )
    print("模型：" + "、".join(models))
    print("种子：" + "、".join(str(seed) for seed in seeds))
    _print_cases(suite)
    print("未调用真实模型。确认后加 --live。")


def _default_out() -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Path.home() / ".novades" / "agent_evals" / stamp


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="真实 AgentLoop + 工具 + 隔离 CAD Host 的模型能力评测"
    )
    parser.add_argument("--live", action="store_true", help="允许调用真实模型")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不调用模型")
    parser.add_argument("--list", action="store_true", help="列出案例")
    parser.add_argument("--replay", default="", help="复放一个 replay.json")
    parser.add_argument("--filter", default="", help="按案例 id/类别筛选")
    parser.add_argument("--cases", default="", help="案例文件")
    parser.add_argument("--acceptance", default="", help="验收条件文件")
    parser.add_argument("--models", default="", help="逗号分隔的模型名")
    parser.add_argument("--seeds", default=None, help="逗号分隔的种子；none 表示不传")
    parser.add_argument("--repair-attempts", type=int, default=None)
    parser.add_argument("--max-steps", type=int, default=None)
    parser.add_argument("--max-run-seconds", type=float, default=None)
    parser.add_argument("--timeout", type=float, default=300.0, help="单次脚本超时")
    parser.add_argument("--out", default="", help="产物目录")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON 报告")
    parser.add_argument("--no-snapshot", action="store_true")
    parser.add_argument("--no-deep", action="store_true")
    parser.add_argument("--vision", action="store_true", help="把所有评测模型视为支持视觉")
    parser.add_argument("--fail-under", type=float, default=None, help="最终通过率下限")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    replay: dict[str, Any] | None = None
    replay_path = Path(args.replay).expanduser() if args.replay else None
    try:
        if replay_path is not None:
            replay = load_replay(replay_path)
            case = _replay_case(replay, replay_path)
            suite = [case]
        else:
            suite = load_suite(
                args.cases or None, args.acceptance or None, args.filter
            )
    except (OSError, ValueError) as exc:
        print("无法加载评测集：{}".format(exc), file=sys.stderr)
        return 2
    if not suite:
        print("没有匹配的评测案例", file=sys.stderr)
        return 2
    if args.list:
        _print_cases(suite)
        return 0

    config = AgentConfigStore().load()
    models = _parse_models(
        args.models,
        str((replay or {}).get("model") or config.provider.model),
    )
    seeds = (
        _parse_seeds(args.seeds)
        if args.seeds is not None
        else [((replay or {}).get("seed")) if replay else 0]
    )
    if not models:
        print("没有模型可评测；请配置模型或传 --models", file=sys.stderr)
        return 2
    if args.dry_run or not args.live:
        _plan(models, seeds, suite)
        if not args.live and not args.dry_run:
            print("未加 --live，退出。", file=sys.stderr)
            return 2
        return 0
    if not config.provider.is_configured:
        print(
            "模型未配置；请设置 NOVADES_AGENT_BASE_URL/NOVADES_AGENT_MODEL "
            "或在应用设置中配置。",
            file=sys.stderr,
        )
        return 2
    if args.max_steps is not None:
        config.max_steps = max(1, int(args.max_steps))
    if args.max_run_seconds is not None:
        config.max_run_seconds = max(0.0, float(args.max_run_seconds))
    if args.vision:
        config.provider.supports_vision = True

    out = Path(args.out).expanduser() if args.out else _default_out()
    out.mkdir(parents=True, exist_ok=True)
    meta = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "output": str(out),
        "models": models,
        "seeds": seeds,
        "case_count": len(suite),
        "cases_file": str(args.cases or ""),
        "acceptance_file": str(args.acceptance or ""),
        "repair_attempts": args.repair_attempts,
        "max_steps": config.max_steps,
        "host_timeout": args.timeout,
        "snapshot": not args.no_snapshot,
        "deep": not args.no_deep,
        "vision_forced": bool(args.vision),
        "replay": str(replay_path) if replay_path else "",
    }
    samples = run_suite(
        suite,
        config,
        models,
        seeds,
        lambda model, seed: SeededProvider(seed),
        repair_attempts=args.repair_attempts,
        snapshot=not args.no_snapshot,
        deep=not args.no_deep,
        host_timeout=args.timeout,
        on_sample=lambda sample, workspace: write_sample(out, sample),
        work_root=out / "workspaces",
    )
    report = write_report(out, samples, meta)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json
          else format_summary(report))
    rate = report["summary"]["overall"]["final_pass_rate"]
    if args.fail_under is not None and rate < float(args.fail_under):
        return 1
    executed = report["summary"]["overall"]["executed"]
    if not executed:
        print("没有执行任何样本（可能全部因视觉能力被跳过）。", file=sys.stderr)
        return 2
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())