# -*- coding: utf-8 -*-
"""Structured design constraints extracted from the user's prompts.

A history summary only keeps clipped user text.  Units, key dimensions, user
corrections and prohibitions are extracted deterministically and persisted on
the session, then injected into every system prompt and into compaction
summaries, so a long task cannot lose them.  Extraction is intentionally
regex-based: it never calls a model and never invents a constraint.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

MAX_DIMENSIONS = 24
MAX_NOTES = 8
MAX_TEXT = 180

_UNIT_ALIASES = {
    "mm": "mm",
    "毫米": "mm",
    "cm": "cm",
    "厘米": "cm",
    "m": "m",
    "米": "m",
    "inch": "inch",
    "in": "inch",
    "英寸": "inch",
    "°": "°",
    "度": "°",
}
_UNIT_RE = re.compile(
    r"(?:单位|采用|使用)\s*(?:为|是|用|取|:|：)?\s*"
    r"(mm|毫米|cm|厘米|inch|英寸|m|米|°|度)(?![a-zA-Z])",
    re.IGNORECASE,
)
_UNIT_SUFFIX_RE = re.compile(
    r"(mm|毫米|cm|厘米|inch|英寸|m|米|°|度)\s*"
    r"(?:为|作|作为)?\s*单位",
    re.IGNORECASE,
)
_NUMBER = r"\d+(?:\.\d+)?"
_LENGTH_UNIT = r"mm|毫米|cm|厘米|inch|英寸|米|m"
_DIMENSION_UNIT = _LENGTH_UNIT + r"|°|度"


def _value_suffix(units: str) -> str:
    return rf"\s*({units})?\s*(?:±\s*({_NUMBER})\s*({units})?)?"


_LABEL_RE = re.compile(
    r"(厚度|壁厚|长度|宽度|高度|直径|孔径|半径|孔距|间距|角度|倒角|圆角|"
    r"外径|内径|(?<![增提变延加])(?:长|宽|高|厚))\s*"
    rf"(?:从\s*-?{_NUMBER}\s*(?:{_DIMENSION_UNIT})?\s*)?"
    rf"(?:为|是|:|：|=|改成|改为|取)?\s*(-?{_NUMBER})"
    + _value_suffix(_DIMENSION_UNIT),
    re.IGNORECASE,
)
_TRIPLE_RE = re.compile(
    rf"({_NUMBER})\s*[x×*]\s*({_NUMBER})\s*[x×*]\s*({_NUMBER})"
    + _value_suffix(_LENGTH_UNIT),
    re.IGNORECASE,
)
_CORRECTION_MARKERS = (
    "改成",
    "改为",
    "更正",
    "修正",
    "不是",
    "不对",
    "错了",
    "应该是",
    "应为",
    "重新设为",
)
_PROHIBITION_MARKERS = (
    "不要",
    "禁止",
    "不能",
    "不得",
    "不允许",
    "切勿",
    "避免",
)
_CLAUSE_RE = re.compile(r"[。；;！!？?\n]+")
# A later message may use the spelled-out label; treat it as the same key so
# "长度100，之后长改成120" replaces instead of accumulating a contradiction.
_LABEL_ALIASES = {"长度": "长", "宽度": "宽", "高度": "高"}
_SCOPE_PREFIX = re.compile(r"^(?:请\s*)?(?:(?:只)?\s*(?:把|将)\s*)?")
_SCOPE_AXIS = re.compile(r"\s*(?:沿\s*([XYZ])|([XYZ])(?=\s*(?:轴|向)))\s*(?:轴|向)?(?:的)?\s*$", re.I)
_UNIT_SCALE = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "inch": 25.4, "°": 1.0}
_SIZE_LABELS = {"x": "长", "y": "宽", "z": "高"}


def _part_scope(prefix: str) -> str:
    prefix = _SCOPE_PREFIX.sub("", prefix.strip(), count=1)
    prefix = _SCOPE_AXIS.sub("", prefix).strip()
    if prefix.startswith(("之后", "然后", "重新", "请", "把", "将")):
        return ""
    match = re.fullmatch(r"(?:零件\s*)?([\w-]{1,40}?)(?:的)?", prefix)
    return match.group(1) if match else ""


def _apply_units(entry: dict[str, str], unit: str, tolerance: str, tol_unit: str) -> None:
    entry["unit"] = _unit(unit or tol_unit)
    if tolerance:
        if unit and tol_unit and _unit(unit) != _unit(tol_unit):
            tolerance = format(
                float(tolerance) * _UNIT_SCALE[_unit(tol_unit)] / _UNIT_SCALE[_unit(unit)],
                ".12g",
            )
        entry["tolerance"] = tolerance


def _clip(text: str, limit: int) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 12)] + " …[截断]"


def _unit(value: Any) -> str:
    return _UNIT_ALIASES.get(str(value or "").strip().lower(), "")


def _label(value: Any) -> str:
    label = str(value or "").strip()
    return _LABEL_ALIASES.get(label, label)


def _expand_size(item: dict[str, Any]) -> list[dict[str, Any]]:
    if _label(item.get("label")) in ("尺寸", "size"):
        match = _TRIPLE_RE.fullmatch(str(item.get("value") or ""))
        if match:
            return [
                {**item, "axis": axis, "label": label, "value": value}
                for (axis, label), value in zip(_SIZE_LABELS.items(), match.groups()[:3])
            ]
    return [item]


def _matching_dimension(
    dimensions: list[dict[str, Any]], incoming: dict[str, Any]
) -> dict[str, Any] | None:
    candidates = [
        item for item in dimensions
        if item["label"] == incoming["label"] and item.get("scope") == incoming.get("scope")
    ]
    axis = incoming.get("axis")
    exact = next((item for item in candidates if item.get("axis") == axis), None)
    if exact is not None:
        return exact
    if len(candidates) == 1 and (not axis or not candidates[0].get("axis")):
        return candidates[0]
    return None


def _empty() -> dict[str, Any]:
    return {
        "units": "",
        "dimensions": [],
        "corrections": [],
        "prohibitions": [],
    }


def normalize(payload: Any) -> dict[str, Any]:
    """Returns a bounded, serialisable constraint payload."""
    data = _empty()
    if not isinstance(payload, dict):
        return data
    data["units"] = _unit(payload.get("units"))
    raw = payload.get("dimensions")
    dimensions = (
        part for item in (raw if isinstance(raw, list) else [])
        if isinstance(item, dict) for part in _expand_size(item)
    )
    for item in dimensions:
        label = _clip(_label(item.get("label")), 24)
        value = _clip(item.get("value"), 48)
        unit = _unit(item.get("unit"))
        scope = _clip(item.get("scope"), 80)
        tolerance = _clip(str(item["tolerance"]), 24) if item.get("tolerance") is not None else ""
        source = str(item.get("source") or "")
        axis = str(item.get("axis") or "").strip().lower()
        if label and value:
            entry = {"label": label, "value": value, "unit": unit}
            if scope:
                entry["scope"] = scope
            if axis in _SIZE_LABELS:
                entry["axis"] = axis
            if tolerance:
                entry["tolerance"] = tolerance
            if source in ("prompt", "manual"):
                entry["source"] = source
            existing = _matching_dimension(data["dimensions"], entry)
            if existing is None:
                data["dimensions"].append(entry)
            else:
                existing.update(entry)
    data["dimensions"] = data["dimensions"][-MAX_DIMENSIONS:]
    for key in ("corrections", "prohibitions"):
        values = payload.get(key)
        notes = []
        for item in values if isinstance(values, (list, tuple)) else []:
            if not isinstance(item, str):
                continue
            note = _clip(item, MAX_TEXT)
            if note and note not in notes:
                notes.append(note)
        data[key] = notes[-MAX_NOTES:]
    return data


def _dimensions(text: str) -> list[dict[str, str]]:
    found = []
    for clause in re.split(r"[，,。；;、！？!\n]+", text):
        for match in _TRIPLE_RE.finditer(clause):
            value = "×".join(match.group(index) for index in (1, 2, 3))
            entry = {"label": "尺寸", "value": value}
            _apply_units(entry, *match.groups()[3:])
            scoped_prefix = re.fullmatch(r"(.*?)尺寸\s*(?:为|是|:|：|=|改成|改为|取)?\s*", clause[:match.start()])
            if scoped_prefix and (scope := _part_scope(scoped_prefix.group(1))):
                entry["scope"] = scope
            found.extend(part for part in _expand_size(entry) if part not in found)
        previous_end = 0
        for match in _LABEL_RE.finditer(clause):
            entry = {"label": _label(match.group(1)), "value": match.group(2)}
            _apply_units(entry, *match.groups()[2:])
            prefix = clause[previous_end:match.start()]
            if scope := _part_scope(prefix):
                entry["scope"] = scope
            direction = _SCOPE_AXIS.search(prefix)
            if direction and entry["label"] in _SIZE_LABELS.values():
                entry["axis"] = (direction.group(1) or direction.group(2)).lower()
            if any(marker in match.group() for marker in ("改成", "改为", "从")):
                entry["_correction"] = "yes"
            previous_end = match.end()
            if entry not in found:
                found.append(entry)
    return found


def _clauses(text: str) -> Iterable[str]:
    for clause in _CLAUSE_RE.split(text or ""):
        clause = clause.strip(" \t-*")
        if clause:
            yield clause


def _notes(text: str, markers: tuple[str, ...]) -> list[str]:
    notes: list[str] = []
    for clause in _clauses(text):
        if any(marker in clause for marker in markers):
            note = _clip(clause, MAX_TEXT)
            if note and note not in notes:
                notes.append(note)
    return notes


def _append_notes(current: list[str], notes: list[str]) -> bool:
    changed = False
    for note in notes:
        if note not in current:
            current.append(note)
            changed = True
    del current[:-MAX_NOTES]
    return changed


def merge_constraints(
    current: Any, text: str
) -> tuple[dict[str, Any], list[str]]:
    """Extracts constraints from one user message and merges them.

    A later dimension with the same label replaces the earlier value; the
    correction clause itself is kept as a note, so the model still sees that
    the user changed their mind.
    """
    data = normalize(current)
    text = str(text or "")
    if not text.strip():
        return data, []
    changed: list[str] = []
    explicit = _UNIT_RE.search(text) or _UNIT_SUFFIX_RE.search(text)
    if explicit:
        unit = _unit(explicit.group(1))
        if unit and unit != data["units"]:
            data["units"] = unit
            changed.append("units")
    for dimension in _dimensions(text):
        correction = dimension.pop("_correction", "")
        dimension["source"] = "prompt"
        existing = _matching_dimension(data["dimensions"], dimension)
        dimension["unit"] = dimension["unit"] or (existing or {}).get("unit") or data["units"]
        # A named correction can refine an older, unscoped dimension when
        # there is no competing part for that label.
        if existing is None and dimension.get("scope") and correction:
            same_label = [item for item in data["dimensions"] if item["label"] == dimension["label"]]
            if len(same_label) == 1 and not same_label[0].get("scope"):
                existing = same_label[0]
        if existing is None:
            data["dimensions"].append(dimension)
            changed.append("dimensions")
        else:
            updated = {**existing, **dimension}
            if updated != existing:
                existing.update(updated)
                changed.append("dimensions")
    if not data["units"]:
        inferred = next(
            (item["unit"] for item in data["dimensions"] if item["unit"]), ""
        )
        if inferred:
            data["units"] = inferred
            changed.append("units")
    if _append_notes(data["corrections"], _notes(text, _CORRECTION_MARKERS)):
        changed.append("corrections")
    if _append_notes(
        data["prohibitions"], _notes(text, _PROHIBITION_MARKERS)
    ):
        changed.append("prohibitions")
    data["dimensions"] = data["dimensions"][-MAX_DIMENSIONS:]
    return data, sorted(set(changed))


def render_constraints(payload: Any) -> list[str]:
    """Renders the structured constraints as short prompt lines."""
    data = normalize(payload)
    lines: list[str] = []
    if data["units"]:
        lines.append("- 单位：{}".format(data["units"]))
    if data["dimensions"]:
        parts = []
        for item in data["dimensions"]:
            text = "{}={}".format(item["label"], item["value"])
            if item.get("axis"):
                text = item["axis"].upper() + " 向" + text
            if item.get("scope"):
                text = item["scope"] + " " + text
            if item.get("tolerance"):
                text += "±" + item["tolerance"]
            if item["unit"]:
                text += " " + item["unit"]
            parts.append(text)
        lines.append("- 关键尺寸：" + "；".join(parts))
    if data["corrections"]:
        lines.extend(
            "- 用户修正：{}".format(note) for note in data["corrections"]
        )
    if data["prohibitions"]:
        lines.extend(
            "- 禁止事项：{}".format(note) for note in data["prohibitions"]
        )
    return lines
