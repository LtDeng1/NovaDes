# -*- coding: utf-8 -*-
"""Default tool registry for the NovaDes CAD agent."""
from __future__ import annotations

from .acceptance import acceptance_tools
from .artifacts import artifact_tools
from .base import BaseTool, ToolRegistry
from .cad import cad_tools
from .checkpoints import checkpoint_tools
from .dfm import dfm_tools
from .documents import document_tools
from .drawing import drawing_tools
from .exact import exact_tools
from .fea import fea_tools
from .fs import fs_tools
from .plan import UpdatePlanTool
from .references import reference_tools
from .scaffold import scaffold_tools
from .skills import skill_tools
from .sph import sph_tools
from .viewport import viewport_tools


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for tool in [
        *cad_tools(),
        *acceptance_tools(),
        *exact_tools(),
        *dfm_tools(),
        *drawing_tools(),
        *document_tools(),
        *reference_tools(),
        *fea_tools(),
        *sph_tools(),
        *viewport_tools(),
        *checkpoint_tools(),
        *fs_tools(),
        *scaffold_tools(),
        *skill_tools(),
        *artifact_tools(),
        UpdatePlanTool(),
    ]:
        registry.register(tool)
    return registry


__all__ = ["BaseTool", "ToolRegistry", "build_default_registry"]
