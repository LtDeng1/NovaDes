# -*- coding: utf-8 -*-
from __future__ import annotations

from cq_editor.widgets.ai_object_snapshot import (
    collect_shapes,
    get_objects,
    item_name,
    selected_names,
)


class FakeItem:
    def __init__(self, name, shape=None, children=()):
        self._name = name
        self.properties = {"Name": name}
        self.shape = shape
        self.children = list(children)
        self._parent = None
        for child in self.children:
            child._parent = self

    def childCount(self):
        return len(self.children)

    def child(self, index):
        return self.children[index]

    def text(self, _column):
        return self._name

    def parent(self):
        return self._parent


class FakeWidget:
    def __init__(self, items):
        self._items = items

    def selectedItems(self):
        return list(self._items)


class FakeTree:
    def __init__(self, root, selected=()):
        self.CQ = root
        self.tree = FakeWidget(selected)


def build_tree():
    shape = object()
    child = FakeItem("底板", shape=shape)
    grandchild = FakeItem("孔阵列", shape=shape)
    child.children.append(grandchild)
    grandchild._parent = child
    assembly = FakeItem("装配体", children=[child])
    root = FakeItem("NovaDes 模型", children=[assembly, FakeItem("草图")])
    return root, assembly, child, grandchild, shape


def test_objects_are_flat_with_depth():
    root, assembly, child, grandchild, _ = build_tree()
    objects = get_objects(FakeTree(root))
    assert [item["name"] for item in objects] == [
        "装配体",
        "底板",
        "孔阵列",
        "草图",
    ]
    assert [item["depth"] for item in objects] == [0, 1, 2, 0]
    assert objects[0]["type"] == "Assembly"
    assert objects[1]["type"] == "object"


def test_missing_tree_is_empty():
    assert get_objects(None) == []
    assert selected_names(None) == []
    assert collect_shapes(None) == []


def test_selected_names_use_cq_depth():
    root, _, child, grandchild, _ = build_tree()
    selected = selected_names(FakeTree(root, selected=[child, grandchild]))
    assert selected == [
        {"name": "底板", "depth": 1},
        {"name": "孔阵列", "depth": 2},
    ]


def test_shapes_are_collected_and_deduplicated():
    root, _, _, _, shape = build_tree()
    shapes = collect_shapes(FakeTree(root))
    assert shapes == [shape]
    assert id(shapes[0]) == id(shape)


def test_item_name_falls_back_to_text():
    item = FakeItem("名称")
    assert item_name(item) == "名称"
    item.properties = None
    assert item_name(item) == "名称"
