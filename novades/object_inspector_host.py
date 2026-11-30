# -*- coding: utf-8 -*-
"""Hosts the topology inspector inside the object-tree panel.

The inspector used to be a separate right-hand dock. It is now an on-demand
third pane under the object tree and its properties editor: the toolbar action
"拓扑检查" reveals it, and selecting a face/edge/vertex highlights that
sub-shape in the 3D viewport.
"""

DEFAULT_INSPECTOR_HEIGHT = 120
MIN_PROPERTIES_HEIGHT = 96
INSPECTOR_SHARE = 0.32


def attach_inline_inspector(object_tree, inspector):
    """Moves ``inspector`` into the object tree's vertical splitter."""
    splitter = getattr(object_tree, "_splitter", None)
    if splitter is None:
        return False

    if inspector.parent() is not splitter:
        splitter.addWidget(inspector)

    inspector.setMinimumHeight(DEFAULT_INSPECTOR_HEIGHT)
    inspector.setToolTip("选择面、边或顶点后，在 3D 视口中高亮对应拓扑")
    inspector.hide()

    actions = getattr(inspector, "_toolbar_actions", [])
    if actions:
        action = actions[0]
        action.setText("拓扑检查")
        action.setToolTip(
            "展开或收起拓扑检查；取消勾选会清除高亮（Esc 仅清除高亮）"
        )
        action.toggled.connect(
            lambda visible: _set_inspector_visible(splitter, inspector, visible)
        )

        # Right-clicking the model tree is the natural place to ask "which
        # faces/edges does this object have?".
        menu = getattr(object_tree, "_context_menu", None)
        if menu is not None:
            menu.addSeparator()
            menu.addAction(action)

    return True


def _set_inspector_visible(splitter, inspector, visible):
    """Shows the inspector with a useful share of the object-tree height."""
    if not visible:
        sizes = splitter.sizes()
        if len(sizes) >= 3 and sizes[2] > 0:
            inspector._inline_height = sizes[2]
        inspector.hide()
        return

    # Remember how tall the properties pane was before the inspector appears;
    # stretching the new pane into it would leave the parameters unreadable.
    # The compact workspace hides that pane entirely, in which case the
    # inspector may use everything below the model tree.
    before = splitter.sizes()
    properties = splitter.widget(1)
    properties_visible = properties is not None and not properties.isHidden()
    properties_height = before[1] if len(before) > 1 else 0

    inspector.show()
    sizes = splitter.sizes()
    if len(sizes) < 3:
        return

    total = sum(sizes)
    if total <= 0:
        total = max(splitter.height(), 480)

    target = getattr(inspector, "_inline_height", 0)
    if target < DEFAULT_INSPECTOR_HEIGHT:
        target = int(total * INSPECTOR_SHARE)
    target = max(DEFAULT_INSPECTOR_HEIGHT, target)
    target = min(target, max(DEFAULT_INSPECTOR_HEIGHT, total - 160))

    remaining = max(0, total - target)
    if properties_visible:
        properties_height = max(properties_height, MIN_PROPERTIES_HEIGHT)
        second = min(properties_height, max(0, remaining - 100))
        first = max(0, remaining - second)
        if first < 100 and second > 100:
            shift = min(second - 100, 100 - first)
            first += shift
            second -= shift
    else:
        first, second = remaining, 0
    splitter.setSizes([first, second, target])
