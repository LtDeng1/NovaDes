# -*- coding: utf-8 -*-
"""Popup menu builders for the AI assistant panel (project / confirm / model)."""
from pathlib import Path

from PySide6.QtWidgets import QMenu, QFileDialog
import qtawesome as qta

from ..agent.attachments import format_attachment_token
from ..agent.contracts import ApprovalMode
from ..projects import KIND_WORKSPACE, default_workspace_path
from ..theme import current_tokens

# Kept for external imports; the live list comes from the configured presets.
MODELS = [
    "GLM-5.3 最高",
    "DeepSeek-V3",
    "DeepSeek-R1 (深度推理)",
    "Claude-3.7 Sonnet",
    "Qwen-2.5-Max",
    "本地大模型 (Ollama)",
]


def _styled_menu(parent):
    menu = QMenu(parent)
    return menu


def _exec_at(menu, button):
    return menu.exec(button.mapToGlobal(button.rect().bottomLeft()))


def _workspace_root(panel):
    getter = getattr(panel, "workspace_root", None)
    if callable(getter):
        try:
            return str(getter())
        except Exception:
            pass
    return str(default_workspace_path())


def choose_project(panel):
    """Lists workspace projects; can add a local folder as a new project."""
    tokens = current_tokens()
    sidebar = _project_sidebar(panel)
    menu = _styled_menu(panel)
    current = getattr(panel, "selected_project", "")
    project_actions = {}
    records = sidebar.project_records() if sidebar is not None else []
    for record in records:
        label = record.name
        if record.kind == KIND_WORKSPACE:
            label += "（工作区）"
        action = menu.addAction(
            qta.icon("fa5s.folder", color=tokens["text_secondary"]), label
        )
        action.setCheckable(True)
        action.setChecked(record.name == current)
        project_actions[action] = record
    if not records:
        empty = menu.addAction("还没有项目")
        empty.setEnabled(False)
    menu.addSeparator()
    a_workspace = menu.addAction(
        qta.icon("fa5s.folder-plus", color=tokens["accent"]), "添加工作区…"
    )

    selected = _exec_at(menu, panel.btn_project)
    if selected in project_actions:
        _select_project(panel, sidebar, project_actions[selected])
    elif selected == a_workspace:
        _add_workspace(panel, sidebar)


def _project_sidebar(panel):
    main_window = getattr(panel, "main_window", None)
    return getattr(main_window, "area_left", None)


def _select_project(panel, sidebar, record):
    if sidebar is not None:
        sidebar.select_project(record)
    else:
        panel.set_project_label(record.name)
    _bind_active_task(sidebar, record.name)


def _bind_active_task(sidebar, name):
    if sidebar is None:
        return
    record = sidebar.active_record()
    if record is None:
        return
    record.project = name
    record.touch()
    sidebar.task_store.save()


def _add_workspace(panel, sidebar):
    folder = QFileDialog.getExistingDirectory(
        panel, "添加工作区", _workspace_root(panel)
    )
    if not folder:
        return
    if sidebar is None:
        panel.set_project_label(Path(folder).name)
        return
    record = sidebar.add_project_path(folder)
    if record is not None:
        _select_project(panel, sidebar, record)


def choose_confirm_mode(panel):
    """Shows the confirm-before-change picker; updates panel state / label."""
    tokens = current_tokens()
    menu = _styled_menu(panel)
    a_confirm = menu.addAction(
        qta.icon("fa5s.check", color=tokens["success"]), "变更前确认 (推荐)"
    )
    a_auto = menu.addAction(
        qta.icon("fa5s.bolt", color=tokens["warning"]), "直接自动应用"
    )

    action = _exec_at(menu, panel.btn_confirm)
    if action == a_confirm:
        panel.confirm_before_change = True
        panel.btn_confirm.setText("变更前确认 ▾")
        _apply_mode(panel, ApprovalMode.ASK)
    elif action == a_auto:
        panel.confirm_before_change = False
        panel.btn_confirm.setText("直接自动应用 ▾")
        _apply_mode(panel, ApprovalMode.AUTO)
    else:
        return
    panel.card.apply_theme(panel._theme)


def _apply_mode(panel, mode):
    handler = getattr(panel, "_apply_approval_mode", None)
    if callable(handler):
        handler(mode)


def choose_model(panel):
    """Opens the model picker; the popup itself lives in ``ai_panel_model_menu``."""
    from .ai_panel_model_menu import show_model_menu

    show_model_menu(panel)


_ATTACH_FILTERS = {
    "step": ("选择 STEP/STL 模型文件", "CAD 实体 (*.step *.stp *.stl)"),
    "code": ("选择代码文件", "Python 脚本 (*.py)"),
    "img": ("选择参考图纸", "图像文件 (*.png *.jpg *.jpeg)"),
}


def choose_attachment(panel):
    """Shows the [+] attachment picker; appends a workspace-relative @file."""
    menu = _styled_menu(panel)
    a_step = menu.addAction("导入 STEP / STL 实体作为上下文")
    a_code = menu.addAction("添加 Python 模块脚本文件")
    a_img = menu.addAction("上传参考图纸 / 截屏图片")
    presenter = getattr(panel, "presenter", None)
    a_parameters = menu.addAction("编辑设计参数…")
    a_parameters.setEnabled(presenter is not None and not presenter.controller.busy)

    action = _exec_at(menu, panel.btn_plus)
    if action is a_parameters and presenter is not None:
        presenter.edit_design_parameters()
        return
    kinds = {a_step: "step", a_code: "code", a_img: "img"}
    kind = kinds.get(action)
    if kind is None:
        return

    root = _workspace_root(panel)
    title, flt = _ATTACH_FILTERS[kind]
    filename, _ = QFileDialog.getOpenFileName(panel, title, root, filter=flt)
    if not filename:
        return
    # Absolute choices are kept: the picker can browse outside the workspace,
    # and the expander accepts a user-selected absolute path as explicit input.
    panel.text_input.append("{} ".format(format_attachment_token(filename, root)))
