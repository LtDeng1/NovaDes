# -*- coding: utf-8 -*-
"""Optional finite-element analysis support (CalculiX adapter)."""
from .analysis import analyze_cantilever, analyze_fea
from .analysis_part import analyze_part
from .beam import DIRECTIONS, generate_cantilever_deck
from .calculix import (
    FeaError,
    find_solver,
    parse_dat,
    plugin_solver_candidates,
    run_deck,
)

__all__ = [
    "DIRECTIONS",
    "FeaError",
    "analyze_cantilever",
    "analyze_fea",
    "analyze_part",
    "find_solver",
    "generate_cantilever_deck",
    "parse_dat",
    "plugin_solver_candidates",
    "run_deck",
]