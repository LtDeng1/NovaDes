# -*- coding: utf-8 -*-
"""Panel-specific styles: AI column, ZCode-style stream and composer."""

QSS_PANELS = r"""
/* ----------------------------- side panels ------------------------------ */
QWidget#ai_assistant_panel {
    background-color: $bg_canvas;
    border-left: 1px solid $border;
    border-right: 1px solid $border;
}
QFrame#ai_panel_header {
    background: transparent;
    border: none;
    border-bottom: 1px solid $divider;
}
QPushButton#panel_toggle {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px;
}
QPushButton#panel_toggle:hover {
    background-color: $bg_hover;
    border-color: $border;
}
QPushButton#panel_toggle:pressed {
    background-color: $accent_soft;
    border-color: $accent;
}
QPushButton#icon_button {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 0px;
}
QPushButton#icon_button:hover {
    background-color: $bg_hover;
    border-color: $border;
}
QLabel#panel_title {
    color: $text;
    font-size: 13px;
    font-weight: 600;
}

/* ----------------------------- composer --------------------------------- */
QFrame#ai_card {
    background: transparent;
    border: none;
}
QFrame#inner_box {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 16px;
}
QFrame#inner_box:hover {
    border-color: $border_strong;
}
QFrame#inner_box[focused="true"] {
    border-color: $accent;
}
QTextEdit#ai_input {
    background: transparent;
    border: none;
    color: $text;
    font-size: 14px;
    selection-background-color: $editor_selection;
    selection-color: $selection_text;
}
QPushButton#ai_chip, QPushButton#ai_context_chip {
    background: transparent;
    border: 1px solid transparent;
    color: $text_secondary;
    font-size: 12px;
    padding: 2px 8px;
    border-radius: 8px;
}
QPushButton#ai_chip[compact="true"] {
    padding: 2px 2px;
}
QPushButton#ai_chip:hover, QPushButton#ai_context_chip:hover {
    background-color: $bg_hover;
    color: $text;
}
QPushButton#ai_context_stats {
    background: transparent;
    border: 1px solid transparent;
    color: $text_muted;
    font-size: 12px;
    padding: 2px 8px;
    border-radius: 8px;
}
QPushButton#ai_context_stats[compact="true"] {
    padding: 2px 2px;
}
QPushButton#ai_icon_button {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px;
}
QPushButton#ai_icon_button:hover {
    background-color: $bg_hover;
    border-color: $border;
}
QPushButton#ai_send_button {
    background-color: $bg_card_alt;
    border: 1px solid $border;
    border-radius: 16px;
}
QPushButton#ai_send_button[active="true"] {
    background-color: $accent_fill;
    border-color: $accent_fill;
}
QPushButton#ai_send_button[active="true"]:hover {
    background-color: $accent_fill_hover;
    border-color: $accent_fill_hover;
}
QPushButton#ai_send_button:pressed {
    background-color: $accent_soft;
}
QPushButton#ai_send_button:disabled {
    background-color: $bg_panel;
    border-color: $divider;
}
QLabel#ai_status_dot {
    border-radius: 3px;
    background-color: $text_disabled;
}
QLabel#ai_status_dot[state="ready"] {
    background-color: $success;
}
QLabel#ai_status_dot[state="busy"] {
    background-color: $warning;
}
QLabel#ai_status_dot[state="error"] {
    background-color: $danger;
}
QLabel#ai_status_text {
    color: $text_muted;
    font-size: 11px;
}

/* ----------------------------- message stream --------------------------- */
QScrollArea#chat_scroll {
    background: transparent;
    border: none;
}
QWidget#chat_view, QWidget#chat_area, QWidget#chat_message_row,
QWidget#chat_row_host, QWidget#chat_actions, QWidget#chat_empty {
    background: transparent;
}
QLabel#chat_bubble[role="user"] {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 12px;
    border-top-right-radius: 2px;
    color: $text;
    font-size: 14px;
    padding: 12px 16px;
}
QLabel#chat_text[role="assistant"] {
    color: $text;
    font-size: 14px;
    background: transparent;
}
QToolButton#chat_action {
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 0px;
}
QToolButton#chat_action:hover {
    background-color: $bg_hover;
}
QLabel#chat_time {
    color: $text_disabled;
    font-size: 11px;
    padding-left: 4px;
}
QLabel#ai_working {
    color: $text_muted;
    font-size: 11px;
    padding-left: 4px;
}
QToolButton#chat_jump_bottom {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 15px;
}
QToolButton#chat_jump_bottom:hover {
    background-color: $bg_card_alt;
    border-color: $border_strong;
}
QLabel#chat_greeting {
    color: $text;
    font-size: 20px;
    font-weight: 600;
}
QLabel#chat_hint {
    color: $text_muted;
    font-size: 12px;
}
QPushButton#prompt_chip {
    background-color: transparent;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 6px 12px;
    color: $text_secondary;
    font-size: 13px;
    text-align: left;
}
QPushButton#prompt_chip:hover {
    background-color: $bg_card;
    border-color: $border_strong;
    color: $text;
}
"""
