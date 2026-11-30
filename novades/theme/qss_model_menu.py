# -*- coding: utf-8 -*-
"""Styles for the composer's model menu popup and thinking chip."""

QSS_MODEL_MENU = r"""
QFrame#model_menu_popup {
    background-color: $bg_card;
    border: 1px solid $border_strong;
    border-radius: 12px;
}
QFrame#model_menu_row {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
}
QFrame#model_menu_row:hover {
    background-color: $bg_hover;
}
QFrame#model_menu_row[selected="true"] {
    background-color: $bg_selected;
}
QLabel#model_menu_row_label {
    color: $text;
    font-size: 12px;
    background: transparent;
}
QLabel#model_menu_row_trailing {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
}
QFrame#model_menu_divider {
    background-color: $divider;
    border: none;
}
QLabel#model_menu_heading {
    color: $text_muted;
    font-size: 11px;
    font-weight: 600;
    background: transparent;
    padding: 6px 8px 4px 8px;
}
QLabel#model_menu_empty {
    color: $text_muted;
    font-size: 12px;
    background: transparent;
    padding: 10px 12px;
}
QLabel#model_menu_effort_label {
    color: $text_muted;
    font-size: 11px;
    background: transparent;
}
QLabel#model_menu_effort_value {
    color: $text;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QScrollArea#model_menu_scroll {
    background: transparent;
    border: none;
}
QScrollArea#model_menu_scroll > QWidget > QWidget {
    background: transparent;
}
"""

__all__ = ["QSS_MODEL_MENU"]
