# -*- coding: utf-8 -*-
"""Template catalogue for the automations page.

Templates mirror ZCode's card grid: a title, a description and a schedule the
user can accept as-is.  Picking one prefills the create page instead of
creating a task immediately.
"""

from dataclasses import dataclass

from .model import KIND_DAILY, KIND_WEEKLY, Schedule

TEMPLATE_ICONS = {
    "export": "fa5s.file-export",
    "screenshot": "fa5s.camera",
    "sweep": "fa5s.sync-alt",
    "review": "fa5s.search",
    "report": "fa5s.clipboard-list",
    "cleanup": "fa5s.broom",
    "archive": "fa5s.archive",
    "backup": "fa5s.hdd",
}


@dataclass(frozen=True)
class AutomationTemplate:
    key: str
    title: str
    description: str
    prompt: str
    icon: str
    schedule: Schedule


def _template(key, title, description, prompt, icon, schedule):
    return AutomationTemplate(key, title, description, prompt, icon, schedule)


TEMPLATES = (
    _template(
        "nightly-export",
        "夜间批量导出",
        "每晚把当前工作区的模型导出为 STEP 与 STL，便于次日直接送样。",
        "导出当前工作区里所有 build123d 模型为 STEP 与 STL，输出到 export 目录，并列出失败的模型。",
        "export",
        Schedule(kind=KIND_DAILY, time="23:30"),
    ),
    _template(
        "weekly-review",
        "每周脚本体检",
        "每周检查脚本中的过时 API、未使用变量和潜在建模错误。",
        "检查当前工作区的脚本，指出过时的 build123d API、未使用变量和可能失败的建模操作，给出修复建议。",
        "review",
        Schedule(kind=KIND_WEEKLY, time="09:00", weekdays=[0]),
    ),
    _template(
        "daily-snapshot",
        "每日视图快照",
        "每天自动渲染四个标准视角并保存高清截图。",
        "渲染当前模型的前视、俯视、左视和等轴测四个视角，保存为 PNG 到 screenshots 目录。",
        "screenshot",
        Schedule(kind=KIND_DAILY, time="18:00"),
    ),
    _template(
        "param-sweep",
        "参数网格扫描",
        "按参数区间批量生成模型并记录关键尺寸，用于方案对比。",
        "对当前模型的长度参数在 20 到 100 之间按 10 步进生成模型，记录每个尺寸的体积与包围盒。",
        "sweep",
        Schedule(kind=KIND_WEEKLY, time="20:00", weekdays=[4]),
    ),
    _template(
        "friday-report",
        "周五进度小结",
        "每周五汇总本周完成的建模任务与待办事项。",
        "汇总本周完成的任务、修改的脚本和仍未解决的报错，生成一段简短的进度小结。",
        "report",
        Schedule(kind=KIND_WEEKLY, time="17:00", weekdays=[4]),
    ),
    _template(
        "workspace-cleanup",
        "工作区清理",
        "定期清理临时导出文件与旧截图，保留最近 7 天。",
        "清理工作区 export 与 screenshots 目录中超过 7 天的文件，并列出被删除的文件。",
        "cleanup",
        Schedule(kind=KIND_WEEKLY, time="08:30", weekdays=[0]),
    ),
)


def template_for(key):
    return next((item for item in TEMPLATES if item.key == key), None)
