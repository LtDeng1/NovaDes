# -*- coding: utf-8 -*-
"""Serialises the NovaDes model tree for agent tools."""
from __future__ import annotations

from typing import Any


def item_name(item) -> str:
    properties = getattr(item, "properties", None)
    if properties is not None:
        try:
            return str(properties["Name"])
        except Exception:
            pass
    return str(item.text(4) or "未命名对象")


def _walk(parent, depth: int, out: list[dict[str, Any]]) -> None:
    for index in range(parent.childCount()):
        item = parent.child(index)
        shape = getattr(item, "shape", None)
        if shape is not None:
            type_name = type(shape).__name__
        elif item.childCount():
            type_name = "Assembly"
        else:
            type_name = type(item).__name__
        out.append(
            {
                "name": item_name(item),
                "type": type_name,
                "depth": depth,
            }
        )
        _walk(item, depth + 1, out)


def get_objects(tree) -> list[dict[str, Any]]:
    root = getattr(tree, "CQ", None) if tree is not None else None
    if root is None:
        return []
    objects: list[dict[str, Any]] = []
    _walk(root, 0, objects)
    return objects


def selected_names(tree) -> list[dict[str, Any]]:
    root = getattr(tree, "CQ", None) if tree is not None else None
    widget = getattr(tree, "tree", None) if tree is not None else None
    if root is None or widget is None:
        return []
    selected = []
    for item in widget.selectedItems():
        node = item
        depth = 0
        while node is not None and node is not root:
            depth += 1
            node = node.parent()
        if node is root:
            selected.append({"name": item_name(item), "depth": depth - 1})
    return selected


def collect_shapes(tree) -> list[Any]:
    root = getattr(tree, "CQ", None) if tree is not None else None
    if root is None:
        return []
    shapes = []
    seen: set[int] = set()

    def collect(item) -> None:
        shape = getattr(item, "shape", None)
        if shape is not None and id(shape) not in seen:
            seen.add(id(shape))
            shapes.append(shape)
        for index in range(item.childCount()):
            collect(item.child(index))

    for index in range(root.childCount()):
        collect(root.child(index))
    return shapes


def named_shapes(tree) -> list[dict[str, Any]]:
    """Returns ``{name, type, shape}`` for every object with geometry.

    Used by geometric verification; the serialisable ``get_objects`` view
    deliberately never exposes shape objects.
    """
    root = getattr(tree, "CQ", None) if tree is not None else None
    if root is None:
        return []
    items: list[dict[str, Any]] = []

    def collect(item) -> None:
        shape = getattr(item, "shape", None)
        if shape is not None:
            items.append(
                {
                    "name": item_name(item),
                    "type": type(shape).__name__,
                    "object_id": getattr(item, "model_object_id", ""),
                    "shape": shape,
                }
            )
        for index in range(item.childCount()):
            collect(item.child(index))

    for index in range(root.childCount()):
        collect(root.child(index))
    return items
