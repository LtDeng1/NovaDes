# -*- coding: utf-8 -*-
"""Widget construction for the ZCode-style task sidebar."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import current_tokens
from .task_sidebar_footer import (
    FAKE_ACCOUNT_EMAIL,
    FAKE_ACCOUNT_NAME,
    SidebarFooter,
)
from .task_sidebar_items import SidebarNavRow
from .task_sidebar_menus import (
    show_filter_menu,
    show_footer_menu,
    show_task_context_menu,
)


def _icon_button(parent, icon_name, tooltip):
    btn = QToolButton(parent)
    btn.setObjectName("sidebar_icon_button")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFixedSize(24, 24)
    btn.setToolTip(tooltip)
    btn.setIcon(qta.icon(icon_name, color=current_tokens()["text_muted"]))
    btn.setIconSize(QSize(14, 14))
    return btn


def _divider(parent):
    line = QFrame(parent)
    line.setObjectName("sidebar_separator")
    line.setFixedHeight(1)
    return line


def build_ui(sidebar):
    """Builds the entire sidebar shell on ``sidebar``."""
    outer = QVBoxLayout(sidebar)
    outer.setContentsMargins(0, 6, 0, 0)
    outer.setSpacing(0)

    top_bar = QHBoxLayout()
    top_bar.setContentsMargins(6, 2, 6, 2)
    top_bar.setSpacing(0)
    top_bar.addStretch()
    sidebar.btn_collapse = QPushButton(sidebar)
    sidebar.btn_collapse.setObjectName("panel_toggle")
    sidebar.btn_collapse.setFixedSize(28, 28)
    sidebar.btn_collapse.setCursor(Qt.CursorShape.PointingHandCursor)
    sidebar.btn_collapse.setToolTip("收起侧边栏")
    sidebar.btn_collapse.clicked.connect(sidebar.toggle_collapse)
    top_bar.addWidget(sidebar.btn_collapse)
    outer.addLayout(top_bar)

    sidebar.rail_icon = QLabel(sidebar)
    sidebar.rail_icon.setObjectName("rail_icon")
    sidebar.rail_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    sidebar.rail_icon.setFixedHeight(22)
    sidebar.rail_icon.hide()
    outer.addWidget(sidebar.rail_icon)

    sidebar.content_widget = QWidget(sidebar)
    content = QVBoxLayout(sidebar.content_widget)
    content.setContentsMargins(0, 0, 0, 0)
    content.setSpacing(0)

    content.addLayout(_build_navigation(sidebar))
    content.addWidget(_divider(sidebar.content_widget))
    content.addLayout(_build_list_header(sidebar))
    content.addWidget(_build_search(sidebar))
    content.addWidget(_build_task_list(sidebar))
    # Workspaces and their tasks share one grouped list; the old name stays
    # as an alias so existing callers keep working.
    sidebar.project_list = sidebar.task_list
    content.addStretch(1)
    outer.addWidget(sidebar.content_widget, stretch=1)

    sidebar.footer = SidebarFooter(
        FAKE_ACCOUNT_NAME, FAKE_ACCOUNT_EMAIL, sidebar
    )
    sidebar.footer.menuRequested.connect(lambda: show_footer_menu(sidebar))
    sidebar.footer.settingsRequested.connect(sidebar._open_preferences)
    outer.addWidget(sidebar.footer)


def _build_navigation(sidebar):
    layout = QVBoxLayout()
    layout.setContentsMargins(8, 4, 8, 10)
    layout.setSpacing(2)

    sidebar.btn_new_task = SidebarNavRow(
        "fa5s.comment-medical", "新建任务", "Ctrl+Shift+N", sidebar.content_widget
    )
    sidebar.btn_new_task.setToolTip("创建新建模设计任务 (Ctrl+Shift+N)")
    sidebar.btn_new_task.clicked.connect(sidebar._on_new_task)
    layout.addWidget(sidebar.btn_new_task)

    sidebar.btn_automation = SidebarNavRow(
        "fa5s.calendar-alt", "自动化", None, sidebar.content_widget
    )
    sidebar.btn_automation.setToolTip("执行批量建模与参数自动化脚本")
    sidebar.btn_automation.clicked.connect(sidebar._on_automation)
    layout.addWidget(sidebar.btn_automation)

    sidebar.btn_plugins = SidebarNavRow(
        "fa5s.puzzle-piece", "插件技能", None, sidebar.content_widget
    )
    sidebar.btn_plugins.setToolTip("浏览与安装 CAD 技能及工具库")
    sidebar.btn_plugins.clicked.connect(sidebar._on_plugins)
    layout.addWidget(sidebar.btn_plugins)
    return layout


def _build_list_header(sidebar):
    """Header for the grouped workspace/task list."""
    header = QHBoxLayout()
    header.setContentsMargins(8, 8, 8, 4)
    header.setSpacing(2)

    title = QLabel("工作区", sidebar.content_widget)
    title.setObjectName("sidebar_list_title")
    title.setContentsMargins(2, 0, 0, 0)
    header.addWidget(title)
    header.addStretch()

    sidebar.btn_search = _icon_button(
        sidebar.content_widget, "fa5s.search", "搜索任务"
    )
    sidebar.btn_search.clicked.connect(sidebar._toggle_search)
    header.addWidget(sidebar.btn_search)

    sidebar.btn_filter = _icon_button(
        sidebar.content_widget, "fa5s.sliders-h", "筛选任务"
    )
    sidebar.btn_filter.clicked.connect(lambda: show_filter_menu(sidebar))
    header.addWidget(sidebar.btn_filter)

    sidebar.btn_add_proj = _icon_button(
        sidebar.content_widget, "fa5s.folder-plus", "添加工作区"
    )
    sidebar.btn_add_proj.clicked.connect(sidebar._on_add_project_file)
    header.addWidget(sidebar.btn_add_proj)
    return header


def _build_search(sidebar):
    sidebar.search_host = QWidget(sidebar.content_widget)
    layout = QHBoxLayout(sidebar.search_host)
    layout.setContentsMargins(8, 0, 8, 8)
    layout.setSpacing(0)

    sidebar.search_edit = QLineEdit(sidebar.search_host)
    sidebar.search_edit.setObjectName("search_input")
    sidebar.search_edit.setPlaceholderText("搜索任务…")
    sidebar.search_edit.setFixedHeight(28)
    sidebar.search_edit.textChanged.connect(sidebar._filter_tasks)
    layout.addWidget(sidebar.search_edit)
    sidebar.search_host.hide()
    return sidebar.search_host


def _build_task_list(sidebar):
    sidebar.task_list = QListWidget(sidebar.content_widget)
    task_list = sidebar.task_list
    task_list.setObjectName("task_list")
    task_list.setFrameShape(QFrame.Shape.NoFrame)
    task_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    task_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    task_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    task_list.setSizeAdjustPolicy(
        QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents
    )
    task_list.setSpacing(0)
    task_list.setViewportMargins(8, 0, 8, 0)
    task_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    task_list.customContextMenuRequested.connect(show_task_context_menu)
    task_list.itemClicked.connect(sidebar._on_task_clicked)
    return task_list


def _build_project_header(sidebar):
    """Legacy header builder kept so old imports keep working."""
    header = QHBoxLayout()
    header.setContentsMargins(8, 10, 8, 4)
    header.setSpacing(2)

    label = QLabel("工作区", sidebar.content_widget)
    label.setObjectName("sidebar_section_label")
    label.setContentsMargins(2, 0, 0, 0)
    header.addWidget(label)
    header.addStretch()

    sidebar.btn_add_proj = _icon_button(
        sidebar.content_widget, "fa5s.folder-plus", "添加工作区"
    )
    sidebar.btn_add_proj.clicked.connect(sidebar._on_add_project_file)
    header.addWidget(sidebar.btn_add_proj)
    return header


def _build_project_list(sidebar):
    """Legacy alias: workspaces and tasks share the grouped list."""
    sidebar.project_list = sidebar.task_list
    return sidebar.task_list
