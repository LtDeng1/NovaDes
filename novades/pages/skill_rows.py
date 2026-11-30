# -*- coding: utf-8 -*-
"""Rows and the folder panel of the skill list."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..agent.skills import USER_SKILLS_DIR, WORKSPACE_SKILLS_DIRS
from .primitives import SectionHeader, label

SCOPES = (("builtin", "内置"), ("user", "用户"), ("project", "项目"))
SCOPE_LABEL = dict(SCOPES)
_RESOURCE_LIMIT = 6


class SkillRow(QFrame):
    """One card: name and title, description, origin and its resource files."""

    def __init__(self, item, parent=None):
        super(SkillRow, self).__init__(parent)
        self.setObjectName("page_card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(3)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(label(item.get("name") or "?", "plugin_card_name", self))
        if item.get("title"):
            top.addWidget(label(item["title"], "page_description", self))
        top.addStretch(1)
        scope = str(item.get("scope") or "builtin")
        top.addWidget(
            label(SCOPE_LABEL.get(scope, scope), "plugin_card_badge", self)
        )
        layout.addLayout(top)

        description = str(item.get("description") or "").strip()
        if description:
            layout.addWidget(_wrapped(description, "page_hint", self))

        resources = list(item.get("resources") or [])
        if resources:
            shown = ", ".join(resources[:_RESOURCE_LIMIT])
            if len(resources) > _RESOURCE_LIMIT:
                shown += " …共 {} 个".format(len(resources))
            layout.addWidget(
                _wrapped("资源文件：{}".format(shown), "page_hint", self)
            )


class RootsPanel(QFrame):
    """The skill folders in the order the agent reads them, lowest first."""

    def __init__(self, parent=None):
        super(RootsPanel, self).__init__(parent)
        self.setObjectName("page_empty_state")
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 12, 16, 12)
        box.setSpacing(4)
        box.addWidget(
            SectionHeader("技能目录（后一层覆盖前一层同名技能）", self)
        )
        self._paths = []
        # Read in this order; a later folder overrides an earlier same-name
        # skill, so the labels spell out which one wins.
        for name in ("内置技能", "用户技能", "项目技能（较低优先级）", "项目技能（优先）"):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(12)
            row.addWidget(label(name, "page_field_label", self))
            path_label = _wrapped("", "page_hint", self)
            row.addWidget(path_label, stretch=1)
            box.addLayout(row)
            self._paths.append(path_label)
        box.addWidget(
            _wrapped(
                "技能是 Markdown 文件：在项目或用户目录下新建 `<名称>.md`，"
                "或建 `<名称>/SKILL.md` 并在旁边放参考文件。"
                "保存后重新打开本页即可看到，AI 通过 load_skill 读取。",
                "page_hint",
                self,
            )
        )

    def show_roots(self, workspace: Path):
        values = [
            "随 NovaDes 提供，不可修改",
            str(Path.home() / USER_SKILLS_DIR),
            *[str(workspace / relative) for relative in WORKSPACE_SKILLS_DIRS],
        ]
        for path_label, text in zip(self._paths, values):
            path_label.setText(text)


def _wrapped(text: str, object_name: str, parent=None):
    widget = label(text, object_name, parent)
    widget.setWordWrap(True)
    return widget


__all__ = ["SCOPES", "RootsPanel", "SkillRow"]
