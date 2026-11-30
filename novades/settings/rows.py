# -*- coding: utf-8 -*-
"""ZCode-style settings content: page shell, cards, rows and dividers."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from .controls import make_control

# Friendly explanations for the settings people actually change.  Rows without
# an entry simply omit the description, like ZCode's compact setting rows.
PARAM_HINTS = {
    "Light/Dark Theme": "在浅色与深色界面之间切换，立即生效。",
    "Color scheme": "编辑器语法高亮的明暗配色。",
    "Font size": "代码编辑器的等宽字体大小。",
    "Line wrap": "超长代码行在编辑器内自动折行。",
    "Autoreload": "脚本文件在外部被修改后自动重新渲染。",
    "Autoreload delay": "检测到文件变化后等待的时间。",
    "Fit automatically": "渲染完成后自动缩放视图以适配模型。",
    "Show navigation cube": "在视口角落显示用于切换视角的立方体。",
    "Use gradient": "使用双色渐变背景替代纯色背景。",
    "Background color": "视口的主背景颜色。",
    "Background color (aux)": "渐变模式下视口顶部的辅助颜色。",
    "Deviation": "网格细分偏差，数值越小曲面越精细。",
    "Angular deviation": "曲面角度细分阈值。",
    "Projection Type": "正交投影更适合工程读图，透视更接近真实视觉。",
    "Stereo Mode": "立体显示设备使用的帧编码方式。",
    "Orbit Method": "拖拽旋转视图时相机围绕模型运动的方式。",
    "Preserve properties on reload": "重新渲染后保留对象原有的显示属性。",
    "Clear all before each run": "每次执行脚本前清空树中的旧模型。",
    "Merge Assemblies": "将装配体节点折叠为单个对象。",
    "STL precision": "导出 STL 时使用的网格精度。",
    "Transparency level": "新建对象的默认透明度。",
    "Reload build123d": "执行脚本前重新导入 build123d 内核。",
    "Add script dir to path": "让脚本能够导入同目录下的模块。",
    "Change working dir to script dir": "执行时把当前工作目录切换到脚本所在位置。",
    "Reload imported modules": "每次执行时重新加载脚本导入的自定义模块。",
}


class SettingsRow(QWidget):
    """A label/description pair on the left and one control on the right."""

    def __init__(self, title, description="", control=None, parent=None):
        super(SettingsRow, self).__init__(parent)
        self.setObjectName("settings_row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(20)

        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(3)

        self.title_label = QLabel(str(title), self)
        self.title_label.setObjectName("settings_row_title")
        self.title_label.setWordWrap(True)
        text.addWidget(self.title_label)

        self.desc_label = QLabel(str(description or ""), self)
        self.desc_label.setObjectName("settings_row_desc")
        self.desc_label.setWordWrap(True)
        self.desc_label.setVisible(bool(description))
        text.addWidget(self.desc_label)
        row.addLayout(text, 1)

        self.control = control
        if control is not None:
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_description(self, text):
        self.desc_label.setText(str(text or ""))
        self.desc_label.setVisible(bool(text))

    def set_highlight(self, highlighted):
        self.setProperty("highlight", bool(highlighted))
        self.style().unpolish(self)
        self.style().polish(self)


class SettingsCard(QFrame):
    """A rounded group of rows separated by hairline dividers."""

    def __init__(self, parent=None):
        super(SettingsCard, self).__init__(parent)
        self.setObjectName("settings_card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._count = 0

    def add_row(self, row):
        if self._count:
            divider = QFrame(self)
            divider.setObjectName("settings_divider")
            divider.setFixedHeight(1)
            self._layout.addWidget(divider)
        self._layout.addWidget(row)
        self._count += 1
        return row

    def count(self):
        return self._count


class SettingsPage(QScrollArea):
    """Scrollable settings page: title, description, grouped cards."""

    def __init__(self, section, win=None, parent=None):
        super(SettingsPage, self).__init__(parent)
        self.setObjectName("settings_page")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.section = section
        self.win = win
        self.rows = []

        body = QWidget(self)
        body.setObjectName("settings_page_body")
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(28, 8, 28, 28)
        self.body_layout.setSpacing(18)

        title = QLabel(section.title, body)
        title.setObjectName("settings_page_title")
        self.body_layout.addWidget(title)

        if section.description:
            description = QLabel(section.description, body)
            description.setObjectName("settings_page_desc")
            description.setWordWrap(True)
            self.body_layout.addWidget(description)

        if section.kind == "agent":
            self._build_agent(body)
        else:
            self._build_parameters(body)
        self.body_layout.addStretch(1)
        self.setWidget(body)

    # ------------------------------------------------------------------
    def new_card(self):
        card = SettingsCard(self)
        self.body_layout.addWidget(card)
        return card

    def add_row(self, card, title, description="", control=None):
        row = SettingsRow(title, description, control, card)
        card.add_row(row)
        self.rows.append(row)
        return row

    def _build_parameters(self, body):
        card = self.new_card()
        for parameter in self.section.parameter.children():
            if not parameter.opts.get("visible", True):
                continue
            if parameter.hasChildren():
                continue
            control = make_control(parameter, card)
            self.add_row(
                card,
                parameter.title() or parameter.name(),
                PARAM_HINTS.get(parameter.name(), ""),
                control,
            )

        if self.section.key == "general":
            self._build_about(body)

    def _build_about(self, body):
        card = self.new_card()
        version = QLabel("NovaDes {}".format(__version__), card)
        version.setObjectName("settings_row_value")
        self.add_row(card, "版本", "当前安装的 NovaDes 发行版本。", version)

    def _build_agent(self, body):
        from .agent import build_agent_cards

        build_agent_cards(self, body)

    def apply_theme(self, theme_name):
        for row in self.rows:
            refresh = getattr(row.control, "_refresh", None)
            if callable(refresh):
                refresh()
            row.update()

    def highlight(self, query):
        needle = (query or "").strip().lower()
        for row in self.rows:
            match = bool(needle) and needle in row.title_label.text().lower()
            row.set_highlight(match)
