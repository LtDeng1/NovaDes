# -*- coding: utf-8 -*-
"""Tolerance-based acceptance criteria for CAD results (public facade).

The implementation is split by responsibility:

* :mod:`acceptance_kinds` — vocabulary, constants and human labels;
* :mod:`acceptance_parse` — validation / normalisation;
* :mod:`acceptance_eval` — basic checks and the public evaluator;
* :mod:`acceptance_eval_extended` — hole relations, wall, assembly, features;
* :mod:`acceptance_summary` — task-level summary with explicit unchecked items.

The historical import path stays valid for callers and tests.
"""
from __future__ import annotations

from .acceptance_eval import evaluate_acceptance
from .acceptance_kinds import (
    DEFAULT_ASSEMBLY_TOLERANCE,
    DEFAULT_HOLE_TOLERANCE,
    DEFAULT_TOLERANCE,
    DEFAULT_WALL_TOLERANCE,
    criterion_label,
)
from .acceptance_parse import parse_criteria
from .acceptance_summary import NOTE, UNCHECKED_TEXT, summarize_acceptance

__all__ = [
    "DEFAULT_ASSEMBLY_TOLERANCE",
    "DEFAULT_HOLE_TOLERANCE",
    "DEFAULT_TOLERANCE",
    "DEFAULT_WALL_TOLERANCE",
    "NOTE",
    "UNCHECKED_TEXT",
    "criterion_label",
    "evaluate_acceptance",
    "parse_criteria",
    "summarize_acceptance",
]