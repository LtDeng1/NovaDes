# -*- coding: utf-8 -*-
"""Keeps the model tree's "清除当前对象" action reliable.

The tree ships that action wired to ``removeSelected``, which only handles
items directly under the CQ root and leaves the action enabled after the
selection becomes empty.  This installer keeps the action state in sync with
the real selection and removes the selected subtree, so clearing an assembly
part removes that part rather than its whole top-level object.
"""

import shiboken6


def install(object_tree):
    """Rewires the existing clear action without editing the oversized tree."""

    action = getattr(object_tree, "_clear_current_action", None)
    if action is None:
        return False

    action.setToolTip("移除当前选中的对象及其子对象；装配零件仅移除该零件")

    # The action was created with ``triggered=removeSelected``; replace that
    # callback so a nested assembly part removes just its own subtree.
    try:
        action.triggered.disconnect()
    except (RuntimeError, TypeError):
        pass
    action.triggered.connect(lambda *_: _clear_current(object_tree))

    # Run after the tree's own handleSelection slot, which enables the action
    # for nested items but returns early when the selection is empty.
    object_tree.tree.itemSelectionChanged.connect(
        lambda: _sync_action(object_tree)
    )
    object_tree.sigObjectsRemoved.connect(lambda *_: _sync_action(object_tree))
    _sync_action(object_tree)
    return True


def _selected_targets(object_tree):
    """Selected CQ items with no selected ancestor, removed once each."""

    selected = [
        item
        for item in object_tree.tree.selectedItems()
        if object_tree._under_cq(item)
    ]
    selected_ids = {id(item) for item in selected}

    targets = []
    for item in selected:
        ancestor = item.parent()
        covered = False
        while ancestor is not None and ancestor is not object_tree.CQ:
            if id(ancestor) in selected_ids:
                covered = True
                break
            ancestor = ancestor.parent()
        if not covered:
            targets.append(item)
    return targets


def _clear_current(object_tree):
    """Removes the selected items and every item below them."""

    targets = _selected_targets(object_tree)
    if not targets:
        _sync_action(object_tree)
        return

    removed_ais = object_tree._subtree_ais(targets)
    parents = []
    seen_parents = set()

    for target in targets:
        parent = target.parent()
        if parent is None:
            continue
        object_tree._detach_mode_radios(target)
        parent.removeChild(target)
        if id(parent) not in seen_parents:
            seen_parents.add(id(parent))
            parents.append(parent)

    # Empty assembly rows have nothing left to show, so drop them too.  A
    # pruned parent can take an ancestor that is also in ``parents`` with it,
    # hence the validity check before each pass.
    for parent in parents:
        if shiboken6.isValid(parent):
            _prune_empty(object_tree, parent)

    object_tree.sigObjectsRemoved.emit(removed_ais)
    _sync_action(object_tree)


def _prune_empty(object_tree, parent):
    """Removes empty assembly rows left behind after their last part is gone."""

    while parent is not None and parent is not object_tree.CQ:
        if parent.childCount() or parent.ais is not None:
            break

        grand = parent.parent()
        if grand is None:
            break

        object_tree._detach_mode_radios(parent)
        grand.removeChild(parent)
        parent = grand


def _sync_action(object_tree):
    """Enables the action exactly when a CQ object is selected."""

    action = getattr(object_tree, "_clear_current_action", None)
    if action is not None:
        action.setEnabled(bool(_selected_targets(object_tree)))
