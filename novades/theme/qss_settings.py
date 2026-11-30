# -*- coding: utf-8 -*-
"""ZCode-style settings dialog styles."""

QSS_SETTINGS = r"""
/* ----------------------------- settings shell --------------------------- */
QDialog#settings_dialog {
    background-color: $bg_window;
}
QWidget#settings_aside {
    background-color: $bg_panel;
    border-right: 1px solid $border;
}
QToolButton#settings_back {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 0px 10px;
    color: $text_secondary;
    font-size: 13px;
    text-align: left;
}
QToolButton#settings_back:hover {
    background-color: $bg_card_alt;
    border-color: $border_strong;
    color: $text;
}
QLineEdit#settings_search {
    background-color: $bg_input;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 5px 8px;
    font-size: 13px;
    selection-background-color: $editor_selection;
}
QLineEdit#settings_search:focus {
    border-color: $accent;
}
QLabel#settings_nav_group {
    color: $text_muted;
    font-size: 11px;
    font-weight: 600;
    background: transparent;
    padding: 0px 10px;
}
QPushButton#settings_nav_row {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px 10px;
    text-align: left;
    color: $text_secondary;
    font-size: 13px;
}
QPushButton#settings_nav_row:hover {
    background-color: $bg_hover;
    color: $text;
}
QPushButton#settings_nav_row:checked {
    background-color: $bg_selected;
    color: $text;
}
QLabel#settings_aside_footer {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
    padding: 0px 10px;
}
QWidget#settings_content, QWidget#settings_page_body,
QWidget#settings_nav_host, QWidget#settings_header {
    background: transparent;
}
QWidget#settings_header {
    border-bottom: 1px solid $border;
}
QLabel#settings_breadcrumb {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#settings_breadcrumb_current {
    color: $text;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QLabel#settings_page_title {
    color: $text;
    font-size: 20px;
    font-weight: 600;
    background: transparent;
}
QLabel#settings_page_desc {
    color: $text_muted;
    font-size: 13px;
    background: transparent;
}

/* ----------------------------- settings card ---------------------------- */
QFrame#settings_card {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 10px;
}
QWidget#settings_row {
    background: transparent;
}
QWidget#settings_row[highlight="true"] {
    background-color: $accent_soft;
    border-radius: 8px;
}
QFrame#settings_divider {
    background-color: $divider;
    border: none;
}
QLabel#settings_row_title {
    color: $text;
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}
QLabel#settings_row_desc {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#settings_row_value {
    color: $text_secondary;
    font-size: 12px;
    background: transparent;
}
QPushButton#settings_row_button {
    background-color: $bg_panel_alt;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 5px 12px;
    color: $text;
    font-size: 12px;
}
QPushButton#settings_row_button:hover {
    background-color: $bg_hover;
    border-color: $border_strong;
}
QPushButton#settings_row_button:focus {
    border-color: $accent;
}
QComboBox#settings_control {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 4px 8px;
    color: $text;
    font-size: 12px;
    min-width: 150px;
}
QComboBox#settings_control:hover {
    border-color: $border_strong;
}
QComboBox#settings_control:focus {
    border-color: $accent;
}
QSpinBox#settings_control, QDoubleSpinBox#settings_control {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 4px 6px;
    color: $text;
    font-size: 12px;
    min-width: 96px;
}
QSpinBox#settings_control:focus, QDoubleSpinBox#settings_control:focus {
    border-color: $accent;
}
QLineEdit#settings_control {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 4px 8px;
    color: $text;
    font-size: 12px;
    min-width: 180px;
}
QLineEdit#settings_control:focus {
    border-color: $accent;
}
"""
