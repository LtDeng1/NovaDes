# -*- coding: utf-8 -*-
"""Tree-item types used by the topology inspector.

Kept in their own module so the inspector widget stays within the project's
300-line limit; importing them from ``cq_object_inspector`` continues to work.
"""

from PySide6.QtWidgets import QTreeWidgetItem


class CQChildItem(QTreeWidgetItem):

    def __init__(
        self, cq_item, label=None, val_str=None, tooltip=None, kind=None, **kwargs
    ):
        display_label = label or type(cq_item).__name__
        display_val = val_str if val_str is not None else str(cq_item)
        super(CQChildItem, self).__init__([display_label, display_val], **kwargs)

        self.cq_item = cq_item
        self.topology_kind = kind
        if tooltip:
            self.setToolTip(1, tooltip)


class CQStackItem(QTreeWidgetItem):

    def __init__(
        self, name, workplane=None, plane=None, val_str="", tooltip=None, **kwargs
    ):
        super(CQStackItem, self).__init__([name, val_str], **kwargs)

        self.workplane = workplane
        self.plane = plane
        if val_str:
            self.setToolTip(1, tooltip or val_str)
