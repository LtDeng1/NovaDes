# -*- coding: utf-8 -*-
"""On-demand CAD skill loader."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..skill_files import SKILL_CONTENT_LIMIT
from ..skills import SkillCatalog, read_section, section_titles
from .base import BaseTool
from .policies import SKILL


def _clip(text: str, limit: int = SKILL_CONTENT_LIMIT) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[已截断 {} 字符]".format(len(text) - limit)


class LoadSkillTool(BaseTool):
    spec = ToolSpec(
        name="load_skill",
        description=(
            "按名称加载 CAD 建模技能。开始建模、检查、制造或专门任务前调用；"
            "返回工作流规则、参数计算、build123d 写法和常见失败原因。"
            "技能若附带模板或参考文件（resources），可用 resource 参数读取其中一个；"
            "长文档可用 section 只读取某个标题下的章节。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "name": {"type": "string", "maxLength": 80},
                "resource": {
                    "type": "string",
                    "maxLength": 200,
                    "description": "技能目录内的资源文件相对路径，可省略。",
                },
                "section": {
                    "type": "string",
                    "maxLength": 120,
                    "description": "只返回该 Markdown 标题下的章节，可省略。",
                },
            },
            "required": ["name"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **SKILL,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        catalog = SkillCatalog(ctx.workspace_root)
        name = str(arguments.get("name") or "")
        resource = str(arguments.get("resource") or "")
        wanted = str(arguments.get("section") or "").strip()
        skill = catalog.load(name)
        if skill is None:
            payload = {
                "ok": False,
                "error": "unknown_skill",
                "message": "没有名为 {} 的技能。".format(name or "(空)"),
                "available": catalog.metadata(),
            }
        else:
            content = skill.content
            payload = {
                "ok": True,
                "name": skill.name,
                "title": skill.title,
                "description": skill.description,
                "source": skill.source,
                "scope": skill.scope,
                "resources": list(skill.resources),
                "content": content,
                "sections": list(section_titles(content)),
            }
            if resource:
                info = catalog.resource(skill.name, resource)[1]
                if info is None:
                    payload["ok"] = False
                    payload["error"] = "unknown_resource"
                    payload["message"] = "技能 {} 中没有资源 {}。".format(
                        skill.name, resource
                    )
                else:
                    content = str(info.get("content") or "")
                    info["content"] = _clip(content)
                    payload["resource"] = info
                    payload["content"] = info["content"]
                    payload["sections"] = list(section_titles(content))
            if payload["ok"] and wanted:
                selected = read_section(content, wanted)
                if selected is None:
                    payload["ok"] = False
                    payload["error"] = "unknown_section"
                    payload["message"] = "{} 中没有章节「{}」。".format(
                        "资源 " + resource if resource else "技能 " + skill.name,
                        wanted,
                    )
                else:
                    payload["section"] = wanted
                    payload["content"] = _clip(selected)
                    if resource:
                        payload["resource"]["content"] = payload["content"]
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(payload, ensure_ascii=False),
            is_error=not payload["ok"],
        )


def skill_tools() -> list[BaseTool]:
    return [LoadSkillTool()]