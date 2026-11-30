# -*- coding: utf-8 -*-
"""Selection helpers mixed into the topology inspector widget."""

from PySide6.QtWidgets import QApplication

from . import topology_info as geom_info


class InspectorActionMixin(object):
    """Lazy geometry details and clipboard export for selected rows."""

    def clear_highlight(self):
        """Clears the temporary highlight without leaving inspection mode."""
        self.clearSelection()
        if self.inspected_items:
            self.sigRemoveObjects.emit(self.inspected_items)
            self.inspected_items.clear()
        self.sigShowPlane.emit(False)
        self._sync_clear_action()

    def _sync_clear_action(self):
        action = getattr(self, "_clear_action", None)
        if action is not None:
            action.setEnabled(bool(self.inspected_items))

    def _enrich_item(self, item):
        """Adds centre/normal/midpoint only for the selected row."""
        kind = getattr(item, "topology_kind", None)
        obj = getattr(item, "cq_item", None)
        if not kind or obj is None:
            return

        cached = getattr(item, "_geometry_detail", None)
        if cached is None:
            cached = geom_info.enrich(kind, obj, item.text(1))
            item._geometry_detail = cached
        item.setText(1, cached[0])
        item.setToolTip(1, cached[1])

    def copy_selection(self):
        """Copies the selected topology rows as tab-separated text."""
        items = self.selectedItems()
        if not items and self.currentItem() is not None:
            items = [self.currentItem()]
        if not items:
            return

        lines = []
        for item in items:
            label, value = item.text(0), item.text(1)
            lines.append("{}\t{}".format(label, value) if value else label)
        QApplication.clipboard().setText("\n".join(lines))
