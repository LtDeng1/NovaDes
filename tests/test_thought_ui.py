# -*- coding: utf-8 -*-
"""Composer thinking controls: the chip, its popup and the level chips."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.agent.reasoning import LEVELS  # noqa: E402
from cq_editor.widgets.ai_effort_section import EffortSection  # noqa: E402
from cq_editor.widgets.ai_thought_chip import ThoughtChip  # noqa: E402
from cq_editor.widgets.ai_thought_popup import ThoughtPopup  # noqa: E402
from cq_editor.widgets.model_settings.reasoning_levels import (  # noqa: E402
    ReasoningLevelEditor,
)

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


# ----------------------------------------------------------------------
# Chip
# ----------------------------------------------------------------------
def test_chip_shows_the_current_label_and_meter_progress():
    chip = ThoughtChip()
    chip.set_levels(LEVELS, "high")
    assert chip.text() == "高"
    assert chip.percent() == 75
    assert chip.isEnabled()


def test_chip_meter_is_empty_at_off():
    chip = ThoughtChip()
    chip.set_levels(LEVELS, "off")
    assert chip.percent() == 0


def test_chip_is_hidden_without_levels_and_inert_with_one():
    chip = ThoughtChip()
    chip.set_levels([], "")
    assert chip.isHidden()
    chip.set_levels(["medium"], "medium")
    assert not chip.isHidden()
    assert not chip.isEnabled()
    assert chip.text() == "中"


def test_chip_cycles_through_next_level():
    from cq_editor.agent.reasoning import next_level

    chip = ThoughtChip()
    chip.set_levels(LEVELS, "max")
    assert next_level(chip.value(), chip.levels()) == "off"


# ----------------------------------------------------------------------
# Effort section / popup
# ----------------------------------------------------------------------
def test_effort_section_emits_the_slider_level():
    section = EffortSection()
    seen = []
    section.levelChanged.connect(seen.append)
    section.set_levels(LEVELS, "off")
    section.slider.levelChanged.emit("max")
    assert seen == ["max"]
    assert section.value.text() == "最高"


def test_effort_section_hides_the_slider_for_a_single_level():
    section = EffortSection()
    section.set_levels(["high"], "high")
    assert not section.isHidden()
    assert section.slider.isHidden()
    assert section.value.text() == "高"


def test_effort_section_hides_itself_without_levels():
    section = EffortSection()
    section.set_levels([], "")
    assert section.isHidden()


def test_slider_fill_tracks_the_level_and_caps_at_max():
    from cq_editor.widgets.ai_thought_slider import ThoughtSlider

    slider = ThoughtSlider()
    slider.set_levels(LEVELS, "off")
    assert slider.fill_ratio() == 0.0
    slider.set_levels(LEVELS, "high")
    assert abs(slider.fill_ratio() - 0.75) < 1e-6
    assert not slider._at_max()
    slider.set_levels(LEVELS, "max")
    assert slider.fill_ratio() == 1.0
    assert slider._at_max()


def test_slider_fill_is_blue_below_max_and_gradient_at_max():
    from cq_editor.widgets.ai_thought_slider import ThoughtSlider

    slider = ThoughtSlider()
    slider.resize(220, 32)
    slider.set_levels(LEVELS, "high")
    pix = slider.grab()
    dpr = pix.devicePixelRatio()
    image = pix.toImage()
    # (40, 10) is between two stops, clear of the white thumb.
    blue = image.pixelColor(int(40 * dpr), int(10 * dpr))
    assert blue.blue() > blue.red() + 80

    slider.set_levels(LEVELS, "max")
    pix = slider.grab()
    dpr = pix.devicePixelRatio()
    image = pix.toImage()
    purple = image.pixelColor(int(190 * dpr), int(10 * dpr))
    assert purple.red() > 100 and purple.blue() > 180


def test_max_effects_animate_and_paint():
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QPainter, QPixmap

    from cq_editor.widgets.ai_thought_fx import FillAnimator, ThoughtEffects

    frames = []
    animator = FillAnimator(None, frames.append)
    animator.snap((0.0, 0.0))
    animator.run((1.0, 4.0))
    animator._frame(0.5)
    assert animator.value == (0.5, 2.0)
    assert frames[-1] == (0.5, 2.0)

    fx = ThoughtEffects()
    before = [bubble.y for bubble in fx._bubbles]
    fx.advance(0.4)
    assert any(bubble.y != y for bubble, y in zip(fx._bubbles, before))
    assert 40 <= fx.glow_alpha() <= 96

    pixmap = QPixmap(180, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    fx.paint(painter, QRectF(0, 0, 180, 22), 11)
    painter.end()


def test_thought_popup_forwards_level_changes():
    popup = ThoughtPopup(LEVELS, "low")
    seen = []
    popup.levelChanged.connect(seen.append)
    popup.effort.slider.levelChanged.emit("medium")
    assert seen == ["medium"]
    assert popup.effort.value.text() == "中"


# ----------------------------------------------------------------------
# Settings level editor
# ----------------------------------------------------------------------
def _values(editor):
    return [chip.value for chip in editor._chips]


def test_editor_builds_one_chip_per_level():
    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "low", "high"])
    assert _values(editor) == ["off", "low", "high"]


def test_editor_appends_a_level():
    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "low"])
    seen = []
    editor.levelsChanged.connect(seen.append)
    editor.begin_edit(2)
    editor._editing[1].setText("max")
    editor._commit_edit()
    assert _values(editor) == ["off", "low", "max"]
    assert seen == [["off", "low", "max"]]


def test_editor_renames_in_place():
    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "low"])
    editor.begin_edit(1)
    editor._editing[1].setText("medium")
    editor._commit_edit()
    assert _values(editor) == ["off", "medium"]


def test_editor_rejects_duplicates_and_blank_names():
    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "low"])
    editor.begin_edit(1)
    editor._editing[1].setText("off")
    editor._commit_edit()
    assert _values(editor) == ["off", "low"]
    editor.begin_edit(2)
    editor._editing[1].setText("   ")
    editor._commit_edit()
    assert _values(editor) == ["off", "low"]


def test_editor_deletes_but_keeps_at_least_one_level():
    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "high"])
    seen = []
    editor.levelsChanged.connect(seen.append)
    editor._delete(0)
    assert _values(editor) == ["high"]
    assert seen == [["high"]]
    editor._delete(0)
    assert _values(editor) == ["high"]
    assert seen == [["high"]]

def test_editor_reorders_levels_with_alt_arrows():
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "low", "high"])
    seen = []
    editor.levelsChanged.connect(seen.append)
    event = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier
    )
    assert editor.eventFilter(editor._chips[0].button, event)
    assert _values(editor) == ["low", "off", "high"]
    assert seen == [["low", "off", "high"]]
    editor.move_level(0, -1)  # edge: stays put, emits nothing
    assert _values(editor) == ["low", "off", "high"]
    assert seen == [["low", "off", "high"]]


def test_editor_commit_pending_applies_an_open_edit():
    editor = ReasoningLevelEditor()
    editor.set_levels(["off", "low"])
    editor.begin_edit(2)
    editor._editing[1].setText("max")
    editor.commit_pending()
    assert _values(editor) == ["off", "low", "max"]


def test_cycle_command_steps_the_chip_and_calls_the_presenter():
    from cq_editor.widgets.ai_panel_commands import PanelCommandsMixin

    class _Card:
        def __init__(self):
            self.btn_thought = ThoughtChip()
            self.btn_thought.set_levels(LEVELS, "low")

    class _Panel(PanelCommandsMixin):
        def __init__(self):
            self.card = _Card()
            self.levels = []

        def _choose_reasoning(self, level):
            self.levels.append(level)

    panel = _Panel()
    panel._cycle_reasoning()
    assert panel.levels == ["medium"]
    panel.card.btn_thought.set_levels(["low"], "low")
    panel._cycle_reasoning()
    assert panel.levels == ["medium"]  # single level: inert
