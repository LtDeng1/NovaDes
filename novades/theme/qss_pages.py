# -*- coding: utf-8 -*-
"""Full-page views: automations, plugin market and their shared primitives."""

QSS_PAGES = r"""
/* ----------------------------- page shell ------------------------------- */
QWidget#page_shell, QWidget#page_body, QWidget#page_content {
    background-color: $bg_window;
}
QFrame#page_header {
    background-color: $bg_window;
    border-bottom: 1px solid $border;
}
QToolButton#page_back {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0px;
}
QToolButton#page_back:hover {
    background-color: $bg_hover;
}
QLabel#page_crumb {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#page_crumb_current {
    color: $text;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QScrollArea#page_scroll {
    background: transparent;
    border: none;
}

/* ----------------------------- typography ------------------------------- */
QLabel#page_title {
    color: $text;
    font-size: 26px;
    font-weight: 600;
    background: transparent;
}
QLabel#page_title_small {
    color: $text;
    font-size: 18px;
    font-weight: 600;
    background: transparent;
}
QLabel#page_description {
    color: $text_muted;
    font-size: 13px;
    background: transparent;
}
QLabel#page_section_title {
    color: $text_secondary;
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}
QLabel#page_field_label {
    color: $text_muted;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QLabel#page_hint {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QFrame#page_divider {
    background-color: $divider;
    border: none;
}

/* ----------------------------- buttons ---------------------------------- */
QPushButton#page_pill {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 0px 12px;
    color: $text_muted;
    font-size: 12px;
}
QPushButton#page_pill[small="true"] {
    border-radius: 10px;
    padding: 0px 10px;
    font-size: 11px;
}
QPushButton#page_pill:hover {
    background-color: $bg_hover;
    color: $text;
}
QPushButton#page_pill:checked {
    background-color: $bg_selected;
    color: $text;
    font-weight: 600;
}
QPushButton#page_button {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 0px 12px;
    color: $text;
    font-size: 12px;
}
QPushButton#page_button:hover {
    background-color: $bg_card_alt;
    border-color: $border_strong;
}
QPushButton#page_primary_button {
    background-color: $accent_fill;
    border: 1px solid $accent_fill;
    border-radius: 7px;
    padding: 0px 14px;
    color: $on_accent;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#page_primary_button:hover {
    background-color: $accent_fill_hover;
    border-color: $accent_fill_hover;
}
QPushButton#page_primary_button:disabled {
    background-color: $bg_panel_alt;
    border-color: $divider;
    color: $text_disabled;
}
QToolButton#page_icon_button {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px;
}
QToolButton#page_icon_button:hover {
    background-color: $bg_hover;
    border-color: $border;
}

/* ----------------------------- inputs ----------------------------------- */
QLineEdit#page_input, QLineEdit#page_search, QComboBox#page_select,
QSpinBox#page_select, QTimeEdit#page_select {
    background-color: $bg_input;
    color: $text;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 4px 8px;
    font-size: 13px;
    selection-background-color: $editor_selection;
}
QLineEdit#page_input {
    font-size: 15px;
}
QLineEdit#page_input:focus, QLineEdit#page_search:focus,
QComboBox#page_select:focus, QSpinBox#page_select:focus,
QTimeEdit#page_select:focus {
    border-color: $accent;
}
QPlainTextEdit#page_textarea {
    background-color: $bg_input;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 8px;
    font-size: 13px;
    selection-background-color: $editor_selection;
}
QPlainTextEdit#page_textarea:focus {
    border-color: $accent;
}

/* ----------------------------- cards ------------------------------------ */
QFrame#page_card, QFrame#plugin_card {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 10px;
}
QFrame#plugin_card:hover {
    background-color: $bg_card_alt;
}
QFrame#automation_card {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 10px;
}
QFrame#automation_card:hover {
    background-color: $bg_card_alt;
}
QFrame#automation_card[lifecycle="completed"] {
    background-color: $bg_panel;
}
QFrame#template_card {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 10px;
}
QFrame#template_card:hover {
    background-color: $bg_card_alt;
    border-color: $border_strong;
}
QFrame#page_empty_state {
    background-color: $bg_panel;
    border: 1px dashed $border_strong;
    border-radius: 12px;
}
QLabel#page_empty_title {
    color: $text_secondary;
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}

/* ----------------------------- automation cards ------------------------- */
QLabel#automation_card_title, QLabel#plugin_card_name,
QLabel#template_card_title {
    color: $text;
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}
QLabel#automation_card_prompt, QLabel#plugin_card_desc,
QLabel#template_card_desc {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
}
QLabel#automation_card_count {
    color: $text_muted;
    font-size: 11px;
    background-color: $bg_panel_alt;
    border-radius: 5px;
    padding: 1px 6px;
}
QLabel#automation_card_status {
    font-size: 11px;
    font-weight: 600;
    background: transparent;
}
QLabel#automation_card_status[role="success"] {
    color: $success;
}
QLabel#automation_card_status[role="danger"] {
    color: $danger;
}
QLabel#automation_card_status[role="text_muted"] {
    color: $text_muted;
}
QLabel#automation_card_schedule, QLabel#template_card_schedule {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
}

/* ----------------------------- plugin rows ------------------------------ */
QLabel#plugin_card_badge {
    color: $text_muted;
    font-size: 10px;
    background-color: $bg_panel_alt;
    border-radius: 4px;
    padding: 1px 5px;
}
QLabel#plugin_card_version {
    color: $accent;
    font-size: 10px;
    background-color: $accent_soft;
    border-radius: 4px;
    padding: 1px 5px;
}
QLabel#plugin_card_state {
    color: $success;
    font-size: 11px;
    background: transparent;
}
QLabel#plugin_detail_desc {
    color: $text_secondary;
    font-size: 13px;
    background: transparent;
}
QLabel#plugin_detail_value {
    color: $text;
    font-size: 12px;
    background: transparent;
}
"""
