# -*- coding: utf-8 -*-
"""Built-in guide: model contract, parameters, assemblies and project layout."""
from __future__ import annotations

from ..skill_files import Skill

MODEL_CONTRACT_SKILL = Skill(
    name="model_contract",
    title="模型契约与项目结构",
    description=(
        "新建零件或装配、拆分脚本、决定参数放在哪里、准备导出时阅读；"
        "规定构建函数、尺寸参数、装配边界、单位、命名与项目目录。"
    ),
    content="""\
# 模型契约与项目结构

读这个技能当：新建零件或装配、拆分脚本、决定参数放在哪里、准备导出文件。

## 一个模型是什么

NovaDes 运行一个 build123d 脚本并把 `show_object(...)` 的对象显示出来。一个可交付
模型应当是“有名字的构建函数 + 一次显式调用”，而不是一串没有名字的操作：

```python
from build123d import *


def bracket_body(width, thickness, bore):
    with BuildPart() as part:
        Box(width, 40, thickness)
        Hole(radius=bore / 2)
    return part.part


bracket = bracket_body(width=40, thickness=6, bore=8)
show_object(bracket, name="bracket")
```

- 构建函数返回 `Shape`，不在函数内部调用 `show_object`。
- 尺寸是函数参数或具名常量；不要在多处重复写同一个魔数。
- 脚本顶层只做参数选择、调用构建函数和 `show_object`。
- 一个脚本一个主交付物；需要多个配置时写多个函数或一个 `CONFIG` 表，不要在
  同一次运行里修改全局变量来“切换配置”。

## 参数与配置

- 用户给出的关键尺寸必须有名字：`plate_width`、`wall`、`bore_d`，不要用 `w1`。
- 推算尺寸写成一个函数或模块级常量，并在注释里给出公式；后续检查要能复算。
- 配置是独立的构建函数，例如 `build_40mm()` 与 `build_60mm()`，不要用运行参数
  偷偷改变同一个函数的行为。
- 圆角、孔、阵列的尺寸如果由壁厚或模数推导，集中在一个 helper 里，避免各特征
  各算一遍。
- 改参数前先用 `inspect_geometry` 记下 `hole_diameters`、`hole_count`、
  `cylinder_radii`、`solid_count`；改完用 `check_acceptance` 的
  `feature_preserved.baseline` 核对这些特征没有被意外改动。
- 只改一个尺寸时优先 `edit_code` 精确替换并带 `expected_revision`，不要用
  `write_and_run` 重写整份脚本。

## 装配边界

- 零件构建函数只返回自己的几何，原点放在功能基准上（底面中心、孔轴线或配合面）。
- 装配脚本调用零件函数，再用 `Location` 定位；不要在零件内部硬编码另一个零件
  的坐标。
- 父级负责装配和干涉检查；子零件单独运行时仍应成立。
- 不要把子零件和装配结果在同一位置同时 `show_object`，否则对象树和体积统计会
  重复。

## 单位、坐标与命名

- 默认单位毫米，角度用度；脚本开头用注释或常量声明单位。
- 世界坐标 +Z 向上；`front` 是从 -Y 看向 +Y，`top` 从 +Z 向下看。
- `show_object(obj, name="...")` 的名字稳定、可读、不含空格；后续检查和验收引用
  这个名字。
- 需要跨改名保留引用时，使用 `show_object(part, name="底板", object_id="base")`，每个对象 ID 在装配中唯一。
- 左右件、配置件用后缀区分：`bracket_left`、`bracket_right`，不要只靠大小写。

## 导出

- 导出是显式动作，由 `export_model` 执行；几何函数不写文件、不调用导出。
- 导出前先运行并确认模型版本是最新的；`model_stale` 时先 `run_current_script`。
- 文件名跟随模型名：`bracket.step`、`bracket.stl`；输出目录由用户或项目约定。
- 工程图用 `export_drawing` 生成 PDF，明确需要的视图、纸张和比例；需要时可
  提供中文标题/注释、尺寸公差、孔标注、中心线、剖视和 GD&T。孔/剖视/形位公差
  只支持 front/top/right；自动孔标注只认内部完整圆柱面，仍应由人工复核。
- 导出后重新读取几何或验收结果，确认导出的是当前版本。

## 项目布局

多文件项目建议：

```text
<project>/
  src/            # 主脚本与零件脚本
  src/lib/        # 共享 helper 与常量
  vendor/         # 外部 STEP 等输入
  STEP/ STL/      # 按需生成的交付文件
  tmp/            # 检查截图和临时文件
```

- 新建项目时调用 `scaffold_project` 创建这些目录、`.gitignore`、`src/lib/`
  和一个可运行的 `src/model.py`；它只补缺失项，不覆盖已有文件。
- 输入文件与生成文件分开；`tmp/` 只放可丢弃内容。
- 只有用户要求时才把导出文件写进项目；否则保持源码可重建。
- 文件只按职责拆分；每个文件保持可独立阅读，避免一个脚本同时承担建模、检查和
  导出三种职责。

## 交付前

1. 运行脚本，确认 `ok=true`。
2. 用 `inspect_geometry` 读取实际包围盒、体积、实体数和有效性。
3. 用户给出的尺寸用 `check_acceptance` 写成带容差的 criteria。
4. 报告改了什么、关键尺寸、跑了哪些检查、哪些没有检查。
""",
    license="MIT",
    extra={"adapted_from": "text-to-cad model-contract"},
)

__all__ = ["MODEL_CONTRACT_SKILL"]