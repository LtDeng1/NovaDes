# -*- coding: utf-8 -*-
"""ZCode-style left sidebar: navigation rows, task list and footer."""

QSS_SIDEBAR = r"""
/* ----------------------------- sidebar shell ---------------------------- */
QWidget#task_sidebar {
    background-color: $bg_panel;
    border-right: 1px solid $border;
}
QLabel#rail_icon {
    color: $text_muted;
}
QFrame#sidebar_separator {
    background-color: $divider;
    border: none;
}

/* ----------------------------- navigation ------------------------------- */
QPushButton#sidebar_nav_row {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
    text-align: left;
}
QPushButton#sidebar_nav_row:hover {
    background-color: $bg_hover;
}
QPushButton#sidebar_nav_row:pressed {
    background-color: $bg_hover;
}
QPushButton#sidebar_nav_row:checked {
    background-color: $bg_selected;
}
QPushButton#sidebar_nav_row:checked QLabel#sidebar_nav_text {
    color: $text;
    font-weight: 600;
}
QPushButton#sidebar_nav_row:disabled {
    background: transparent;
}
QPushButton#sidebar_nav_row:disabled QLabel#sidebar_nav_text,
QPushButton#sidebar_nav_row:disabled QLabel#sidebar_nav_shortcut {
    color: $text_disabled;
}
QLabel#sidebar_nav_text {
    color: $text;
    font-size: 14px;
    background: transparent;
}
QLabel#sidebar_nav_shortcut {
    color: $text_muted;
    font-size: 10px;
    background: transparent;
}

/* ----------------------------- list header ------------------------------ */
QLabel#sidebar_list_title {
    color: $text_secondary;
    font-size: 14px;
    font-weight: 600;
    background: transparent;
}
QLabel#sidebar_section_label {
    color: $text_muted;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QToolButton#sidebar_icon_button,
QPushButton#sidebar_icon_button {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px;
}
QToolButton#sidebar_icon_button:hover,
QPushButton#sidebar_icon_button:hover {
    background-color: $bg_hover;
    color: $text;
}
QToolButton#sidebar_icon_button:pressed,
QPushButton#sidebar_icon_button:pressed {
    background-color: $bg_pressed;
}

/* ----------------------------- search ----------------------------------- */
QLineEdit#search_input {
    background-color: $bg_input;
    color: $text;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
    selection-background-color: $editor_selection;
}
QLineEdit#search_input:focus {
    border-color: $accent;
}

/* ----------------------------- lists ------------------------------------ */
QListWidget#task_list, QListWidget#project_list {
    background: transparent;
    border: none;
    outline: none;
    padding: 0px;
}
QListWidget#task_list::item, QListWidget#project_list::item {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
}

/* ----------------------------- workspace groups -------------------------- */
QWidget#workspace_row {
    background: transparent;
    border: none;
    border-radius: 8px;
}
QWidget#workspace_row:hover {
    background-color: $bg_hover;
}
QToolButton#workspace_chevron {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 0px;
}
QToolButton#workspace_chevron:hover {
    background-color: $bg_card_alt;
}
QLabel#sidebar_workspace_name {
    color: $text_secondary;
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}
QLabel#sidebar_workspace_meta {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
}

/* ----------------------------- rows ------------------------------------- */
QWidget#task_row, QWidget#project_row {
    background: transparent;
    border: none;
    border-radius: 8px;
}
QWidget#task_row:hover, QWidget#project_row:hover {
    background-color: $bg_hover;
}
QWidget#task_row[active="true"] {
    background-color: $bg_selected;
}
QLabel#sidebar_task_title {
    color: $text;
    font-size: 14px;
    background: transparent;
}
QLabel#sidebar_task_meta {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#sidebar_project_name {
    color: $text_secondary;
    font-size: 14px;
    background: transparent;
}
QLabel#sidebar_project_meta {
    color: $text_muted;
    font-size: 10px;
    background: transparent;
}
QToolButton#sidebar_row_action {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 0px;
}
QToolButton#sidebar_row_action:hover {
    background-color: $bg_card_alt;
}

/* ----------------------------- footer ----------------------------------- */
QWidget#sidebar_footer {
    background: transparent;
}
QPushButton#sidebar_profile {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0px;
    text-align: left;
}
QPushButton#sidebar_profile:hover {
    background-color: $bg_hover;
}
QLabel#sidebar_avatar {
    background-color: $bg_card_alt;
    border: 1px solid $border;
    border-radius: 12px;
}
QLabel#sidebar_profile_name {
    color: $text;
    font-size: 14px;
    font-weight: 600;
    background: transparent;
}
QLabel#sidebar_profile_sub {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
}
"""
