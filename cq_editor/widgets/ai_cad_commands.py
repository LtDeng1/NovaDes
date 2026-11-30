# -*- coding: utf-8 -*-
"""
Natural-language -> build123d code templates used by the AI assistant panel.
Kept separate from the panel widget so the UI file stays under the 300-line
project limit.
"""

HELP_TEXT = (
    "您可以直接在输入框中输入自然语言设计指令，例如：\n"
    " - '创建一个法兰盘'\n"
    " - '创建一个圆柱体'\n"
    " - '创建一个齿轮'\n"
    " - '创建一个中空箱体'\n"
    "AI 将自动生成对应的 build123d 建模脚本并在 3D 视图中呈现！"
)

_HELP = "help"
_CLEAR = "clear"


def interpret_prompt(prompt):
    """
    Maps a natural-language CAD request to build123d code.

    Returns (code, reply): ``code`` is a build123d script or None (when the
    prompt asked for help); ``reply`` is the assistant chat reply text or
    None (when a script was produced).
    """
    lower = prompt.lower()

    if "法兰" in prompt or "flange" in lower:
        return _flange(), None
    if "圆柱" in prompt or "cylinder" in lower:
        return _cylinder(), None
    if "齿轮" in prompt or "gear" in lower:
        return _gear(), None
    if "箱" in prompt or "box" in lower or "立方体" in prompt or "方块" in prompt:
        return _box(), None
    if "/clear" in prompt:
        return _clear(), None
    if "/help" in prompt:
        return None, HELP_TEXT
    return _fallback(prompt), None


def _flange():
    return """# 由 AI 自动生成的法兰盘设计
from build123d import *

with BuildPart() as part:
    Cylinder(radius=30, height=8)
    with Locations((0, 0, 8)):
        Cylinder(radius=16, height=16)
    Hole(radius=8)
    with PolarLocations(radius=23, count=4):
        Hole(radius=3)

show_object(part)
"""


def _cylinder():
    return """# 由 AI 自动生成的圆柱体
from build123d import *

with BuildPart() as part:
    Cylinder(radius=15, height=40)
    fillet(part.edges().filter_by(Axis.Z), radius=1)

show_object(part)
"""


def _gear():
    return """# 由 AI 自动生成的齿轮模型
from build123d import *

with BuildPart() as part:
    Cylinder(radius=25, height=8)
    Hole(radius=6)
    with PolarLocations(radius=25, count=16):
        Box(4, 5, 8)

show_object(part)
"""


def _box():
    return """# 由 AI 自动生成的箱体结构
from build123d import *

with BuildPart() as part:
    Box(40, 40, 30)
    fillet(part.edges().filter_by(Axis.Z), radius=3)
    offset(amount=-2, openings=part.faces().sort_by(Axis.Z)[-1])

show_object(part)
"""


def _clear():
    return """# 新建工程
from build123d import *

with BuildPart() as part:
    Box(10, 10, 10)

show_object(part)
"""


def _fallback(prompt):
    return f"""# AI 建模指令: {prompt}
from build123d import *

with BuildPart() as part:
    Box(30, 20, 15)
    fillet(part.edges().filter_by(Axis.Z), radius=2)

show_object(part)
"""
