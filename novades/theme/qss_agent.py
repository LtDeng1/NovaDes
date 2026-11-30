# -*- coding: utf-8 -*-
"""Styles for agent tool summary rows, notices, approval and settings."""

QSS_AGENT = r"""
/* ----------------------------- agent tool rows -------------------------- */
QLabel#ai_status_dot[state="config"] {
    background-color: $warning;
}
QWidget#chat_tool_row, QWidget#chat_tool_header {
    background: transparent;
    border: none;
}
QLabel#chat_tool_title {
    color: $text_muted;
    font-size: 14px;
}
QLabel#chat_tool_title[hover="true"] {
    color: $text;
}
QLabel#chat_tool_status {
    color: $text_muted;
    font-size: 12px;
}
QLabel#chat_tool_status[state="running"] {
    color: $warning;
}
QLabel#chat_tool_status[state="done"] {
    color: $success;
}
QLabel#chat_tool_status[state="error"],
QLabel#chat_tool_status[state="denied"] {
    color: $danger;
}
QToolButton#chat_tool_toggle {
    background: transparent;
    border: none;
    border-radius: 4px;
}
QToolButton#chat_tool_toggle:hover {
    background-color: $bg_hover;
}
QPlainTextEdit#chat_tool_detail {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 10px;
    color: $text_secondary;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    padding: 6px;
}

/* --------------------------- reasoning block ---------------------------- */
QWidget#chat_reasoning, QWidget#chat_reasoning_header {
    background: transparent;
    border: none;
}
QLabel#chat_reasoning_label {
    color: $text_muted;
    font-size: 14px;
}
QLabel#chat_reasoning_summary {
    color: $text_disabled;
    font-size: 14px;
}
QToolButton#chat_reasoning_toggle {
    background: transparent;
    border: none;
    border-radius: 4px;
}
QToolButton#chat_reasoning_toggle:hover {
    background-color: $bg_hover;
}
QFrame#chat_reasoning_rule {
    background-color: $border;
    border: none;
}
QPlainTextEdit#chat_reasoning_body {
    color: $text_muted;
    font-size: 14px;
    background: transparent;
    border: none;
    padding-left: 12px;
}

/* ----------------------------- agent notices ---------------------------- */
QFrame#chat_notice {
    background: transparent;
    border: none;
}
QLabel#chat_notice_text {
    color: $text_muted;
    font-size: 12px;
}
QFrame#chat_notice[kind="warning"] QLabel#chat_notice_text {
    color: $warning;
}
QFrame#chat_notice[kind="error"] QLabel#chat_notice_text {
    color: $danger;
}
QFrame#chat_notice[kind="success"] QLabel#chat_notice_text {
    color: $success;
}

/* ----------------------------- approval dialog -------------------------- */
QLabel#approval_title {
    color: $text;
    font-size: 15px;
    font-weight: 600;
}
QLabel#approval_tool {
    color: $text_secondary;
    font-size: 12px;
}
QLabel#approval_risk {
    color: $warning;
    font-size: 11px;
}
QLabel#approval_hint {
    color: $text_muted;
    font-size: 12px;
}
QPlainTextEdit#approval_diff {
    background-color: $editor_bg;
    border: 1px solid $border;
    border-radius: 6px;
    color: $editor_text;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    padding: 6px;
}
QLabel#settings_status[ok="true"] {
    color: $success;
}
QLabel#settings_status[ok="false"] {
    color: $danger;
}
"""
