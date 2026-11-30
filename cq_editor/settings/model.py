# -*- coding: utf-8 -*-
"""Settings navigation model built from the existing Parameter trees."""

from dataclasses import dataclass

GROUPS = (
    ("basics", "基础"),
    ("workspace", "工作区"),
    ("agent", "AI 助手"),
)

SECTION_ORDER = ("viewer", "editor", "object_tree", "debugger")

SECTION_ICONS = {
    "general": "fa5s.sliders-h",
    "viewer": "fa5s.cube",
    "editor": "fa5s.code",
    "object_tree": "fa5s.sitemap",
    "debugger": "fa5s.bug",
    "agent": "fa5s.robot",
}

SECTION_HINTS = {
    "general": "界面外观与工作区行为。",
    "viewer": "渲染精度、背景颜色、相机投影与立体显示。",
    "editor": "代码字体、自动重载与配色主题。",
    "object_tree": "模型重载、装配体合并与显示透明度。",
    "debugger": "脚本执行环境与模块热重载。",
    "agent": "模型接口与工具调用的确认策略。",
}

# pyqtgraph only fills list editors from ``values`` at construction time, so
# the old Preferences dialog patched these after the fact.  Keep doing it.
_LIST_LIMITS = {
    "Color scheme": ["Light", "Dark"],
    "Projection Type": [
        "Orthographic",
        "Perspective",
        "Stereo",
        "MonoLeftEye",
        "MonoRightEye",
    ],
    "Stereo Mode": [
        "QuadBuffer",
        "Anaglyph",
        "RowInterlaced",
        "ColumnInterlaced",
        "ChessBoard",
        "SideBySide",
        "OverUnder",
    ],
    "Light/Dark Theme": ["Light", "Dark"],
    "Orbit Method": ["Turntable", "Trackball"],
}


@dataclass
class SettingsSection:
    key: str
    title: str
    icon: str
    description: str
    group: str
    parameter: object = None
    kind: str = "parameters"

    def matches(self, query):
        """True when the query appears in the title or any visible setting."""
        needle = (query or "").strip().lower()
        if not needle:
            return True
        if needle in self.title.lower():
            return True
        if self.parameter is None:
            return False
        for child in self.parameter.children():
            title = str(child.title() or child.name() or "")
            if needle in title.lower() or needle in child.name().lower():
                return True
        return False


def _apply_list_limits(parameter):
    for child in parameter.children():
        values = _LIST_LIMITS.get(child.name())
        if values:
            child.setLimits(list(values))


def build_sections(win, components=None):
    """Builds the nav sections from the main window's Parameter trees."""
    components = components if components is not None else getattr(win, "components", {})
    sections = []

    general = getattr(win, "preferences", None)
    if general is not None and len(general.children()) > 0:
        sections.append(
            SettingsSection(
                key="general",
                title="常规",
                icon=SECTION_ICONS["general"],
                description=SECTION_HINTS["general"],
                group="basics",
                parameter=general,
            )
        )

    keys = [key for key in SECTION_ORDER if key in components]
    keys.extend(
        key
        for key, comp in components.items()
        if key not in keys and getattr(comp, "preferences", None) is not None
    )
    for key in keys:
        comp = components.get(key)
        parameter = getattr(comp, "preferences", None)
        if parameter is None or len(parameter.children()) == 0:
            continue
        _apply_list_limits(parameter)
        sections.append(
            SettingsSection(
                key=key,
                title=getattr(comp, "name", key),
                icon=SECTION_ICONS.get(key, "fa5s.cog"),
                description=SECTION_HINTS.get(
                    key, str(parameter.opts.get("title") or "")
                ),
                group="workspace",
                parameter=parameter,
            )
        )

    sections.append(
        SettingsSection(
            key="agent",
            title="AI 助手",
            icon=SECTION_ICONS["agent"],
            description=SECTION_HINTS["agent"],
            group="agent",
            kind="agent",
        )
    )
    return sections


def sections_for_group(sections, group):
    return [section for section in sections if section.group == group]
