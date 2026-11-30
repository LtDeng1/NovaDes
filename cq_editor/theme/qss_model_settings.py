# -*- coding: utf-8 -*-
"""Styles for the ZCode-style model settings page."""

QSS_MODEL_SETTINGS = r"""
QDialog#model_settings_dialog {
    background-color: $bg_window;
}
QLabel#model_page_desc {
    color: $text_secondary;
    font-size: 13px;
    background: transparent;
}
QLabel#model_page_hint {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
}

/* ------------------------------- split card ------------------------------ */
QFrame#model_settings_card {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 12px;
}
QFrame#model_settings_divider {
    background-color: $border;
    border: none;
}

/* ------------------------------ navigation ------------------------------ */
QWidget#model_nav_rail {
    background: transparent;
    border: none;
}
QLabel#model_nav_group {
    color: $text_muted;
    font-size: 11px;
    font-weight: 600;
    background: transparent;
    padding-left: 8px;
}
QFrame#model_nav_item {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
}
QFrame#model_nav_item:hover {
    background-color: $bg_hover;
    border-color: $border_strong;
}
QFrame#model_nav_item[selected="true"] {
    background-color: $bg_selected;
    border-color: $border_strong;
}
QFrame#model_nav_item[dropTarget="true"] {
    border-color: $accent;
}
QLabel#model_nav_label {
    color: $text;
    font-size: 13px;
    background: transparent;
}

/* -------------------------------- detail -------------------------------- */
QWidget#model_detail {
    background: transparent;
}
QScrollArea#model_detail_scroll {
    background: transparent;
    border: none;
}
QScrollArea#model_detail_scroll > QWidget > QWidget {
    background: transparent;
}
QLabel#model_detail_name {
    color: $text;
    font-size: 15px;
    font-weight: 600;
    background: transparent;
}
QLineEdit#model_detail_name_edit {
    background-color: $bg_input;
    border: 1px solid $accent;
    border-radius: 7px;
    color: $text;
    font-size: 14px;
    font-weight: 600;
    padding: 2px 8px;
}
QToolButton#model_more_button {
    background: transparent;
    border: none;
    border-radius: 6px;
}
QToolButton#model_more_button:hover {
    background-color: $bg_hover;
}
QLabel#model_field_label {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QFrame#model_input_group {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 8px;
}
QFrame#model_input_group:focus-within {
    border-color: $accent;
}
QLineEdit#model_input {
    background: transparent;
    border: none;
    color: $text;
    font-size: 13px;
    padding: 0px;
    selection-background-color: $editor_selection;
}
QLineEdit#model_input:disabled {
    color: $text_muted;
}
QToolButton#model_input_action {
    background: transparent;
    border: none;
    border-radius: 5px;
}
QToolButton#model_input_action:hover {
    background-color: $bg_hover;
}
/* ------------------------------ model list ------------------------------ */
QFrame#model_list_frame {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 8px;
}
QFrame#model_row {
    background: transparent;
    border: none;
}
QFrame#model_row:hover {
    background-color: $bg_hover;
}
QLabel#model_row_name {
    color: $text;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
    background: transparent;
}
QToolButton#model_row_delete {
    background: transparent;
    border: none;
    border-radius: 5px;
}
QToolButton#model_row_delete:hover {
    background-color: $bg_card_alt;
}
QFrame#model_list_empty {
    background: transparent;
    border: 1px dashed $border_strong;
    border-radius: 8px;
}
QLabel#model_empty_text {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#model_test_status {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#model_test_status[ok="true"] {
    color: $success;
}
QLabel#model_test_status[ok="false"] {
    color: $danger;
}

/* -------------------------------- buttons ------------------------------- */
QPushButton#model_secondary_button {
    background-color: $bg_panel_alt;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 0px 12px;
    color: $text;
    font-size: 12px;
}
QPushButton#model_secondary_button:hover {
    background-color: $bg_hover;
    border-color: $border_strong;
}
QPushButton#model_secondary_button:disabled {
    color: $text_disabled;
}
QPushButton#model_primary_button {
    background-color: $accent_fill;
    border: 1px solid $accent_fill;
    border-radius: 7px;
    padding: 0px 14px;
    color: $on_accent;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#model_primary_button:hover {
    background-color: $accent_fill_hover;
    border-color: $accent_fill_hover;
}
QPushButton#model_add_button {
    background: transparent;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 0px 10px;
    color: $text_secondary;
    font-size: 12px;
}
QPushButton#model_add_button:hover {
    background-color: $bg_hover;
    border-color: $border_strong;
    color: $text;
}

/* --------------------------- thinking levels ---------------------------- */
QFrame#reason_chip {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 8px;
}
QFrame#reason_chip:hover {
    border-color: $border_strong;
    background-color: $bg_hover;
}
QFrame#reason_chip[editing="true"] {
    border-color: $accent;
}
QPushButton#reason_chip_button {
    background: transparent;
    border: none;
    color: $text;
    font-size: 12px;
    padding: 0px 8px;
    text-align: left;
}
QToolButton#reason_chip_delete {
    background: transparent;
    border: none;
    border-radius: 4px;
}
QToolButton#reason_chip_delete:hover {
    background-color: $bg_selected;
}
QLineEdit#reason_chip_input {
    background: transparent;
    border: none;
    color: $text;
    font-size: 12px;
    padding: 0px 7px;
    selection-background-color: $editor_selection;
}
QPushButton#reason_add_button {
    background: transparent;
    border: 1px dashed $border_strong;
    border-radius: 8px;
    color: $text_secondary;
    font-size: 12px;
    padding: 0px 10px;
}
QPushButton#reason_add_button:hover {
    color: $text;
    border-color: $accent;
}

/* ------------------------------ small forms ----------------------------- */
QDialog#model_form_dialog {
    background-color: $bg_window;
}
QLabel#model_form_title {
    color: $text;
    font-size: 15px;
    font-weight: 600;
    background: transparent;
}
QLabel#model_form_hint {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLineEdit#model_form_input {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 8px;
    color: $text;
    font-size: 13px;
    padding: 0px 9px;
    selection-background-color: $editor_selection;
}
QLineEdit#model_form_input:focus {
    border-color: $accent;
}
"""
