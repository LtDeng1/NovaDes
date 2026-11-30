# -*- coding: utf-8 -*-
"""Styles for the task-plan card and the prompt queue above the composer.

Split out of ``qss_agent`` so both stylesheet modules stay under 300 lines.
"""

QSS_PLAN_QUEUE = r"""
/* ------------------------------ plan card ------------------------------- */
QFrame#chat_plan_panel {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 12px;
}
QWidget#chat_plan_header {
    background: transparent;
    border: none;
}
QLabel#chat_plan_title {
    color: $text;
    font-size: 13px;
}
QLabel#chat_plan_count {
    color: $text_disabled;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
}
QToolButton#chat_plan_toggle {
    background: transparent;
    border: none;
    border-radius: 4px;
}
QToolButton#chat_plan_toggle:hover {
    background-color: $bg_hover;
}
QLabel#chat_plan_text {
    color: $text_secondary;
    font-size: 13px;
}
QLabel#chat_plan_text[status="in_progress"] {
    color: $text;
}
QLabel#chat_plan_text[status="completed"] {
    color: $text_disabled;
}

/* ----------------------------- prompt queue ----------------------------- */
QFrame#chat_queue_panel {
    background-color: $bg_card;
    border: 1px solid $border;
    border-top-left-radius: 14px;
    border-top-right-radius: 14px;
    border-bottom-left-radius: 0;
    border-bottom-right-radius: 0;
}
QFrame#chat_queue_row {
    background: transparent;
    border: none;
    border-radius: 8px;
}
QFrame#chat_queue_row:hover {
    background-color: $bg_hover;
}
QFrame#chat_queue_row[dropTarget="true"] {
    border: 1px solid $border_strong;
}
QLabel#chat_queue_text {
    color: $text_secondary;
    font-size: 13px;
}
QToolButton#chat_queue_action {
    background: transparent;
    border: none;
    border-radius: 4px;
}
QToolButton#chat_queue_action:hover {
    background-color: $bg_hover;
}
QFrame#chat_queue_banner {
    background-color: $bg_card_alt;
    border: 1px solid $border;
    border-radius: 8px;
}
QLabel#chat_queue_banner_text {
    color: $text_secondary;
    font-size: 12px;
}
QToolButton#chat_queue_resume {
    background: transparent;
    border: 1px solid $border;
    border-radius: 6px;
    color: $text_secondary;
    font-size: 12px;
    padding: 2px 8px;
}
QToolButton#chat_queue_resume:hover {
    background-color: $bg_hover;
    color: $text;
}
"""
