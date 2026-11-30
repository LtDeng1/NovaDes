# -*- coding: utf-8 -*-
"""Create the standard CAD project layout without overwriting user files."""
from __future__ import annotations

from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..workspace_files import atomic_write_text
from .base import BaseTool
from .fs_common import fail, ok, resolve
from .policies import WORKSPACE_WRITE

DIRECTORIES = (
    "src",
    "src/lib",
    "vendor",
    "STEP",
    "STL",
    "GLB",
    "3MF",
    "DXF",
    "tmp",
)

GITIGNORE = """\
/STEP/
/STL/
/GLB/
/3MF/
/DXF/
/tmp/
__pycache__/
"""

LIB_INIT = '''\
"""Shared helpers and constants for this project."""
'''

STARTER = '''\
from build123d import *

WIDTH = 60.0
DEPTH = 40.0
THICKNESS = 4.0


def build_plate(width=WIDTH, depth=DEPTH, thickness=THICKNESS):
    with BuildPart() as part:
        Box(width, depth, thickness)
    return part.part


plate = build_plate()
show_object(plate, name="plate")
'''


class ScaffoldProjectTool(BaseTool):
    spec = ToolSpec(
        name="scaffold_project",
        description=(
            "在工作区内创建标准 CAD 项目布局：src/、src/lib/、vendor/、"
            "STEP/、STL/、GLB/、3MF/、DXF/、tmp/，以及 .gitignore、"
            "src/lib/__init__.py 和一个可运行的 src/model.py 起始脚本。"
            "只创建不存在的目录和文件，绝不覆盖已有内容。path 省略时用工作区根目录。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 500},
                "starter": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **WORKSPACE_WRITE,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        target = resolve(
            ctx.workspace_root, str(arguments.get("path") or ".")
        )
        if target is None:
            return fail(
                "path_outside_workspace",
                message="项目路径必须位于工作区内。",
            )
        if target.exists() and not target.is_dir():
            return fail(
                "not_a_directory",
                message="目标路径已存在且不是目录。",
            )
        created: list[str] = []
        skipped: list[str] = []
        try:
            for relative in DIRECTORIES:
                folder = target / relative
                if folder.exists():
                    if not folder.is_dir():
                        return fail(
                            "path_conflict",
                            path=relative,
                            message="同名路径已存在且不是目录。",
                        )
                    skipped.append(relative + "/")
                    continue
                folder.mkdir(parents=True)
                created.append(relative + "/")
            files = {".gitignore": GITIGNORE, "src/lib/__init__.py": LIB_INIT}
            if bool(arguments.get("starter", True)):
                files["src/model.py"] = STARTER
            for relative, content in files.items():
                path = target / relative
                if path.exists():
                    skipped.append(relative)
                    continue
                atomic_write_text(path, content)
                created.append(relative)
        except OSError as exc:
            return fail(
                "scaffold_failed",
                message=str(exc),
                created=created,
            )
        return ok(
            {
                "ok": True,
                "root": str(target),
                "created": created,
                "skipped": skipped,
                "next_steps": [
                    "打开 src/model.py，运行后再修改尺寸。",
                    "导出文件写到 STEP/、STL/ 等目录，临时截图放 tmp/。",
                    "共享 helper 放 src/lib/，外部 STEP 放 vendor/。",
                ],
            }
        )


def scaffold_tools() -> list[BaseTool]:
    return [ScaffoldProjectTool()]


__all__ = ["ScaffoldProjectTool", "scaffold_tools"]