# -*- coding: utf-8 -*-
"""Compatibility entry point for the built-in skills.

The catalog itself now lives in :mod:`builtin_skills`; this module keeps the
old ``from .skill_data import builtin_skills`` import working.
"""
from __future__ import annotations

from .builtin_skills import builtin_skill_list
from .skill_files import Skill


def builtin_skills() -> list[Skill]:
    return builtin_skill_list()


__all__ = ["builtin_skills"]