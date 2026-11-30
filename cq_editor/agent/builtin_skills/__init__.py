# -*- coding: utf-8 -*-
"""Built-in skill catalog.

The original short skills live in :mod:`basic`; the workflow guides are one
module each so every file stays small and a guide can be edited without
touching the others.
"""
from __future__ import annotations

from ..skill_files import Skill
from .basic import BASIC_SKILLS
from .guide_inspection import INSPECTION_SKILL
from .guide_manufacturing import MANUFACTURING_SKILL
from .guide_model import MODEL_CONTRACT_SKILL
from .guide_snapshot import SNAPSHOT_SKILL
from .guide_sph import SPH_SKILL

GUIDE_SKILLS = [
    MODEL_CONTRACT_SKILL,
    INSPECTION_SKILL,
    SNAPSHOT_SKILL,
    MANUFACTURING_SKILL,
    SPH_SKILL,
]


def builtin_skill_list() -> list[Skill]:
    return [*GUIDE_SKILLS, *BASIC_SKILLS]


__all__ = ["BASIC_SKILLS", "GUIDE_SKILLS", "builtin_skill_list"]