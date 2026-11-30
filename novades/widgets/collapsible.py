# -*- coding: utf-8 -*-
"""Splitter-based collapse/expand behaviour shared by the side panels."""


class SplitterCollapsibleMixin:
    """Collapses a widget that lives in the main window's horizontal splitter.

    Subclasses define the width bounds as class attributes and implement the
    ``_apply_collapsed`` / ``_update_collapse_tooltips`` hooks to hide their
    inner content and update the toggle button.
    """

    COLLAPSED_WIDTH = 42
    EXPANDED_MIN_WIDTH = 200
    EXPANDED_MAX_WIDTH = 450
    DEFAULT_WIDTH = 260

    is_collapsed = False

    def _find_splitter(self):
        """Returns (splitter, index-of-self) or (None, None)."""
        mw = getattr(self, "main_window", None)
        splitter = getattr(mw, "main_splitter", None) if mw else None
        if splitter is None:
            return None, None
        for i in range(splitter.count()):
            if splitter.widget(i) is self:
                return splitter, i
        return splitter, None

    def toggle_collapse(self):
        """Toggles collapsing and expanding of the panel."""
        splitter, idx = self._find_splitter()

        if not self.is_collapsed:
            if splitter is not None and idx is not None:
                sizes = splitter.sizes()
                if sizes[idx] > 60:
                    self._saved_width = sizes[idx]
            self.is_collapsed = True
            self._apply_collapsed(False)
            self.setMinimumWidth(self.COLLAPSED_WIDTH)
            self.setMaximumWidth(self.COLLAPSED_WIDTH)
            if splitter is not None and idx is not None:
                sizes = list(splitter.sizes())
                sizes[idx] = self.COLLAPSED_WIDTH
                splitter.setSizes(sizes)
            self._update_collapse_tooltips(True)
        else:
            self.is_collapsed = False
            self.setMinimumWidth(self.EXPANDED_MIN_WIDTH)
            self.setMaximumWidth(self.EXPANDED_MAX_WIDTH)
            self._apply_collapsed(True)
            if splitter is not None and idx is not None:
                w = max(
                    getattr(self, "_saved_width", self.DEFAULT_WIDTH),
                    self.EXPANDED_MIN_WIDTH,
                )
                sizes = list(splitter.sizes())
                sizes[idx] = w
                splitter.setSizes(sizes)
            self._update_collapse_tooltips(False)

    def _apply_collapsed(self, visible):
        """Hook: show/hide the inner content. Default does nothing."""

    def _update_collapse_tooltips(self, collapsed):
        """Hook: update the collapse button tooltip. Default does nothing."""
