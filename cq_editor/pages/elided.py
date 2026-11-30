# -*- coding: utf-8 -*-
"""Page-level re-export of the shared elided label.

The sidebar already ships :class:`ElidedLabel`; pages use it too so long
schedule and description strings shrink with an ellipsis instead of being
clipped mid-glyph or forcing the card wider.
"""

from ..widgets.elided_label import ElidedLabel

__all__ = ["ElidedLabel"]
