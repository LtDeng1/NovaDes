# -*- coding: utf-8 -*-
"""Session-level structured design constraints.

The extraction rules live in :mod:`design_constraints`; this mixin keeps the
mutable session field and its persistence hook out of the dataclass body.
"""
from __future__ import annotations

import time
from typing import Any

from .design_constraints import merge_constraints, normalize, render_constraints


class DesignConstraintsMixin:
    def merge_design_constraints(self, text: str) -> bool:
        """Extracts constraints from a user prompt; returns True when changed."""
        current, changed = merge_constraints(self.design_constraints, text)
        if not changed:
            return False
        self.design_constraints = current
        self.updated_at = time.time()
        self._changed()
        return True

    def set_design_dimensions(self, dimensions: list[dict[str, Any]]) -> None:
        current = normalize(self.design_constraints)
        updated = normalize({**current, "dimensions": dimensions})
        previous = {
            (item.get("scope", ""), item["label"], item.get("axis", "")): item
            for item in current["dimensions"]
        }
        for item in updated["dimensions"]:
            old = previous.get((item.get("scope", ""), item["label"], item.get("axis", "")), {})
            comparison = {key: value for key, value in old.items() if key != "source"}
            if item != comparison:
                item["source"] = "manual"
            elif old.get("source"):
                item["source"] = old["source"]
        if updated != current:
            self.design_constraints = updated
            self.updated_at = time.time()
            self._changed()

    def design_constraint_lines(self) -> list[str]:
        return render_constraints(self.design_constraints)
