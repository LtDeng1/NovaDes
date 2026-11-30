# -*- coding: utf-8 -*-
"""Deprecated prompt-eval entry point.

The old path sent a prompt straight to the model, parsed a full script and ran
it, without ``AgentLoop``, tools, runtime feedback or independent acceptance.
It now delegates to the closed-loop evaluator so there is a single evaluation
semantics.  Use ``python -m evals.run_agent_eval --live`` and read the
deprecation note when invoking this module directly.
"""
from __future__ import annotations

import sys

from .run_agent_eval import main as agent_main


def main(argv: list[str] | None = None) -> int:
    print(
        "evals.run_prompt_eval 已弃用：请使用 evals.run_agent_eval（相同的真实闭环链路）。",
        file=sys.stderr,
    )
    return agent_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main"]