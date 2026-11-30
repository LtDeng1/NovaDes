from enum import Enum


class DisplayMode(Enum):
    """How a single object is drawn. HIDDEN means it is erased from the view."""

    HIDDEN = "隐藏"
    WIREFRAME = "线框"
    TRANSPARENT = "透明"
    SHADED = "着色"


class GlobalMode(Enum):
    """Panel-wide override. AS_SET means every object keeps its own DisplayMode."""

    AS_SET = "独立设置"
    WIREFRAME = "线框"
    TRANSPARENT = "透明"
    SHADED = "着色"


def effective_mode(item: DisplayMode, glob: GlobalMode) -> DisplayMode:

    # An override never unhides an object.
    if item is DisplayMode.HIDDEN:
        return DisplayMode.HIDDEN

    if glob is GlobalMode.AS_SET:
        return item

    return DisplayMode[glob.name]


HIDDEN_COL, WIREFRAME_COL, TRANSPARENT_COL, SHADED_COL, NAME_COL = range(5)
