# -*- coding: utf-8 -*-
"""The original short built-in skills (gears, sheet metal, assembly, fillet)."""
from __future__ import annotations

from ..skill_files import Skill

BASIC_SKILLS = [
    Skill(
        name="gears",
        title="直齿轮 / 齿轮副",
        description="模数、齿数、中心距、齿顶圆、轴孔与两轮啮合；避免用布尔近似齿轮。",
        content="""\
# 齿轮建模
- 基本参数用变量表示：模数 m、齿数 z、压力角 20°、齿宽 b、轴孔 d。
- 分度圆 d_p = m*z；齿顶圆 d_a = m*(z+2)；齿根圆 d_f = m*(z-2.5)。
- 中心距 a = m*(z1+z2)/2。先算中心距，再放第二个齿轮，不要目测。
- build123d 优先使用 `SpurGear(module=m, teeth=z, thickness=b)`（若当前版本
  提供）；没有时不要手写近似梯形齿，先向用户说明并改用参数化轮廓。
- 轴孔在齿轮本体完成后用 `Hole(radius=d/2)` 或 `Cylinder` 布尔差集，保留
  一个清晰的 BuildPart 上下文。
- 两轮啮合时用 `Location((a, 0, 0))` 放置从动轮；检查齿面不互相穿透。
- 完成后检查 `shape.is_valid()` 和包围盒；把 m、z1、z2、a 写进总结。
""",
    ),
    Skill(
        name="sheet_metal",
        title="钣金件",
        description="等厚壁、折弯半径、K 因子展开长度与折弯顺序；避免零半径折弯。",
        content="""\
# 钣金建模
- 壁厚 t 必须全局一致；用变量 `T`，所有偏置/抽壳都引用它。
- 折弯内半径 r 取 0.5T～1.5T，禁止 r=0。圆弧折弯用 `fillet` 或显式圆弧，
  不要用尖角代替。
- 展开长度按中性层估算：BA = (π/180)*角度*(r + K*T)，K 取 0.33～0.44；
  L_flat = 各直边之和 + 各折弯 BA。
- 建模顺序：先做平板轮廓 → 折弯 → 最后开孔和切边，避免孔跨在折弯圆角上。
- 孔到折弯线的距离至少 1.5T；孔边到板边至少 1T。
- 用 `inspect_geometry` 检查单实体、体积和包围盒；钣金必须是一个有效实体。
- 输出总结时列出 T、折弯半径、折弯角度、展开长度。
""",
    ),
    Skill(
        name="assembly",
        title="装配与定位",
        description="用 Location 组合零件、检查干涉和包围盒；保持零件命名与原点一致。",
        content="""\
# 装配建模
- 每个零件先独立建好并命名（`show_object(part, name="bearing")`），再用
  `Location` 平移/旋转组合；不要在零件内部硬编码其他零件的坐标。
- 常用定位：`Location((x, y, z))`、`Location((x, y, z), (rx, ry, rz))`。
- 配合优先按功能面定位：孔轴同轴、底面贴合、端面对齐；先定基准件。
- 布尔组合只用于最终展示或检查干涉；需要单独零件时保留独立对象。
- 干涉检查：用 `a & b` 得到相交体后比较 `volume`；若用 `a.intersect(b)`，
  它返回 `ShapeList`，必须 `sum(p.volume for p in parts)`，不能直接取 `.volume`；
  在 `inspect_geometry` 之外不要谎称“已检查”。
- 完成后报告每个零件的包围盒、总装配包围盒和最小间隙。
- 大量阵列用 `PolarLocations`/`GridLocations`，但先验证单个实例尺寸。
""",
    ),
    Skill(
        name="fillet_repair",
        title="圆角修复",
        description="圆角失败时按半径、相邻边、相切边和顺序逐步排查，而不是反复重试。",
        content="""\
# 圆角/倒角失败修复
- 先读取完整 traceback 和失败行；确认是 `fillet`、`chamfer` 还是选择边失败。
- 常见原因：
  1. 半径大于相邻面的可用宽度或大于壁厚的一半；
  2. 两条边在顶点处相互干涉，或边不连续；
  3. 在孔/切除之后才加圆角，局部拓扑已经破碎；
  4. 选到了相切边或隐藏边，导致圆角链意外延伸。
- 修复顺序：减小半径（每次减半）→ 把圆角提前到开孔/切除之前 → 用
  `edges().filter_by(Axis.Z)` / `group_by` 精确选边 → 分多次小圆角代替一次
  大圆角。
- 每次修改只改一个因素，保存 revision；同样参数同样错误连续出现两次就停，
  改方案而不是继续重试。
- 二维圆角矩形 `RectangleRounded(width, height, radius)` 要求
  `width > 2*radius` 且 `height > 2*radius`（严格大于）。用
  `min(radius, half_width, half_height)` 截断时相等仍会报
  `width and height must be > 2*radius`；应留安全余量，例如
  `r = min(radius, 0.99 * half_width, 0.99 * half_height)`。当圆角半径等于
  半宽/半高、截面实际是圆端时，直接用 `Ellipse` 或 `Circle`，不要用圆角矩形逼近。
- 圆角后检查 `is_valid()`、实体数量是否仍为 1、体积变化是否合理。
""",
    ),
]

__all__ = ["BASIC_SKILLS"]