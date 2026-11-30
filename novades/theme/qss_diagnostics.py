# -*- coding: utf-8 -*-
"""Inline runtime-diagnostic banner styles."""

QSS_DIAGNOSTICS = r"""
QFrame#diagnostic_banner {
    background-color: $status_error_bg;
    border: none;
    border-bottom: 1px solid $danger;
}
QLabel#diagnostic_title {
    color: $status_error_fg;
    font-size: 12px;
    font-weight: 600;
}
QLabel#diagnostic_detail {
    color: $text_secondary;
    font-size: 11px;
}
QPushButton#diagnostic_button {
    background-color: $bg_card;
    color: $text;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 3px 9px;
    font-size: 11px;
}
QPushButton#diagnostic_button:hover {
    background-color: $bg_card_alt;
    border-color: $border_strong;
}
QPushButton#diagnostic_primary {
    background-color: $accent_fill;
    color: $on_accent;
    border: 1px solid $accent_fill;
    border-radius: 5px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#diagnostic_primary:hover {
    background-color: $accent_fill_hover;
    border-color: $accent_fill_hover;
}
QPushButton#diagnostic_close {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 0px;
}
QPushButton#diagnostic_close:hover {
    background-color: $bg_hover;
}
"""
