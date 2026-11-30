# -*- coding: utf-8 -*-
"""AI assistant settings rows embedded in the main settings dialog."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from ..agent.config import AgentConfigStore
from ..agent.contracts import ApprovalMode
from ..agent.profiles import active_profile
from ..widgets.elided_label import ElidedLabel
from .controls import ToggleSwitch


def _presenter(win):
    panel = getattr(win, "area_bottom_right", None)
    return getattr(panel, "presenter", None) if panel is not None else None


def _summary(presenter):
    if presenter is None:
        return "Agent 尚未初始化，请先重启应用。"
    config = presenter.controller.config
    provider = config.provider
    if not provider.base_url or not provider.model:
        return "尚未配置模型接口，AI 助手暂时不可用。"
    active = active_profile(config)
    if active is not None and active.name:
        return "{} · {}".format(active.name, provider.model)
    return "{} · {}".format(provider.model, provider.base_url)


def _approval_checked(presenter):
    if presenter is None:
        return True
    mode = presenter.controller.config.approval_mode
    return mode == ApprovalMode.ASK or str(mode) == ApprovalMode.ASK.value


def build_agent_cards(page, body):
    """Adds model-endpoint and approval rows for the AI assistant section."""
    presenter = _presenter(page.win)
    card = page.new_card()

    config_button = QPushButton("配置...", card)
    config_button.setObjectName("settings_row_button")
    config_button.setCursor(Qt.CursorShape.PointingHandCursor)
    config_button.setEnabled(presenter is not None)
    model_row = page.add_row(card, "模型接口", _summary(presenter), config_button)

    toggle = ToggleSwitch(card)
    toggle.setChecked(_approval_checked(presenter))
    toggle.setEnabled(presenter is not None)
    page.add_row(
        card,
        "变更前确认",
        "写入脚本或运行代码前先显示差异并等待确认；关闭后直接自动应用。",
        toggle,
    )

    path = (
        presenter.controller.config_store.path
        if presenter is not None
        else AgentConfigStore().path
    )
    path_label = ElidedLabel(str(path), card)
    path_label.setObjectName("settings_row_value")
    path_label.setFixedWidth(250)
    page.add_row(
        card,
        "配置文件",
        "模型接口与确认策略保存在本地配置文件中。",
        path_label,
    )

    def configure():
        if presenter is None:
            return
        presenter.open_settings()
        model_row.set_description(_summary(presenter))

    def set_approval(checked):
        if presenter is None:
            return
        presenter.set_approval_mode(
            ApprovalMode.ASK if checked else ApprovalMode.AUTO
        )

    config_button.clicked.connect(configure)
    toggle.toggled.connect(set_approval)
