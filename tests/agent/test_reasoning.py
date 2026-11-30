# -*- coding: utf-8 -*-
"""Thinking-level vocabulary shared by the composer, settings and the wire."""
from __future__ import annotations

from cq_editor.agent.reasoning import (
    EFFORT_MAP,
    LABELS,
    LEVELS,
    effort_for,
    is_off,
    label_for,
    next_level,
    normalize,
    progress,
    thinking_levels,
)


def test_levels_are_ordered_low_to_high():
    assert LEVELS == ("off", "low", "medium", "high", "max")
    assert thinking_levels(LEVELS) == ["low", "medium", "high", "max"]


def test_off_family_spellings_are_recognised():
    for value in ("off", "false", "no", "none", "nothink", "no-think", "no_think", "OFF"):
        assert is_off(value)
    for value in ("low", "high", "max", ""):
        assert not is_off(value)


def test_labels_cover_the_scale_and_fall_back_to_the_raw_value():
    for level in LEVELS:
        assert LABELS[level]
    assert label_for("high") == "高"
    assert label_for("custom") == "custom"
    assert label_for("") == "关闭"


def test_effort_is_omitted_only_for_off():
    assert effort_for("off") == ""
    assert effort_for("") == ""
    for value in ("low", "medium", "high"):
        assert effort_for(value) == value
    assert effort_for("max") == "high"
    assert effort_for("ultra") == "high"


def test_effort_map_matches_the_documented_folding():
    assert EFFORT_MAP["max"] == "high"
    assert EFFORT_MAP["minimal"] == "minimal"


def test_normalize_clamps_to_a_known_level():
    levels = ["off", "low", "high"]
    assert normalize("high", levels) == "high"
    assert normalize("medium", levels) == "off"
    assert normalize("", []) == "off"


def test_progress_counts_only_thinking_levels():
    levels = list(LEVELS)
    assert progress("off", levels) == (0, 4)
    assert progress("low", levels) == (1, 4)
    assert progress("max", levels) == (4, 4)
    assert progress("nonsense", levels) == (0, 4)
    assert progress("off", []) == (0, 1)


def test_progress_without_an_off_level_starts_at_one():
    assert progress("low", ["low", "high"]) == (1, 2)


def test_next_level_wraps_and_handles_unknown_values():
    levels = list(LEVELS)
    assert next_level("off", levels) == "low"
    assert next_level("max", levels) == "off"
    assert next_level("nonsense", levels) == "off"
    assert next_level("", []) == "off"
    assert next_level("low", ["low", "high"]) == "high"