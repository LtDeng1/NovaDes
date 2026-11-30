# -*- coding: utf-8 -*-
"""Built-in guide: measurement, acceptance and the check-each-change loop."""
from __future__ import annotations

from ..skill_files import Skill

INSPECTION_SKILL = Skill(
    name="inspection",
    title="检查、测量与验收",
    description=(
        "运行成功后证明尺寸、改动后自检、用户提出验收要求时阅读；"
        "规定检查矩阵、测量语义、容差、模型版本和“未检查”的报告方式。"
    ),
    content="""\
# 检查、测量与验收

读这个技能当：运行成功后需要证明尺寸、改动后需要自检、用户提出验收要求。

## 第一原则

- 只有工具返回的测量值算证据；脚本里的算式、注释和你的推测都不算。
- 运行成功只证明“脚本没有抛异常”，不证明尺寸、特征或装配正确。
- 没检查的项目必须写“未检查”，不能写成“通过”。
- 检查失败就是失败；不能把失败描述成“基本符合”或“应该没问题”。

## 检查矩阵

| 改动 | 必须检查 | 工具 |
| --- | --- | --- |
| 用户给出的尺寸、孔径、数量 | 实际值与目标值在容差内 | `check_acceptance` |
| 由设计推导的尺寸（壁厚、间隙、中心距） | 先算出目标值，再验收 | `check_acceptance` / `inspect_geometry` |
| 新增或修改可见几何 | 从能看清该特征的视角截图 | `capture_viewport`（仅视觉模型） |
| 提示中提到的对象、零件、引用 | 对象存在且类型正确 | `inspect_geometry` 的 `objects` |
| 装配、阵列、布尔组合 | 对象数、实体数、总体包围盒 | `inspect_geometry` / `check_acceptance` |
| 导出 STEP | 版本最新、文件回读通过 | `export_model` 的 `model_version` 与 `readback` |
| 导出 STL 等 | 版本最新、文件写出，并复核可测量项 | `export_model` + `inspect_document`（支持的文件格式） |
| 布尔、拓扑、自交、装配干涉 | 有效性、错误代码、干涉体积 | `check_geometry` |
| 制造工艺要求 | 按 CNC/钣金/注塑/打印规则检查 | `check_dfm` |
| 2D/DXF 或工程图 PDF | 导出后重新读取或验收，确认视图、尺寸、孔标注、剖视与 GD&T 是否符合模型 | `export_model` / `export_drawing` |
| 外部 STEP/BREP/STL | 文件路径、包围盒、体积、有效性 | `inspect_document` |
| 需要后续引用的对象/面 | 记录 ref、fingerprint 与质心 | `list_references` |
| 结构强度（可选） | netgen 与 CalculiX 真正求解；区分 beam 趋势与 part 完整模式 | `run_fea`（缺失依赖时写“未检查”） |

一次改动通常只需要其中一行；不要为了“看起来严谨”把矩阵全部跑一遍。

## inspect_geometry 的语义

- `totals.volume`、`totals.area` 是当前显示对象的总和；同一几何被重复
  `show_object` 会重复计入，先确认对象树没有重复。
- `totals.bbox_size` 是轴对齐总包围盒，只证明整体外形范围，不证明特征位置。
- `objects[].cylinder_radii` 是该对象所有圆柱面的半径集合（去重、最多 20 个），
  不是孔位，也不是孔数；它适合判断“有没有这个直径的圆柱面”，不适合判断阵列
  间距。
- `counts.solids` 是该对象的实体数；多个对象时用 `totals.solid_count`。
- `valid` 是内核的有效性检查，尽力而为；`valid=true` 不代表尺寸正确。
- 这些值来自模型树里的实际形状，不是从脚本重算的；对象丢失时 `objects` 会变少。
- 测量值保留内核原始精度参与容差比较，只有界面显示才舍入；不要因为 JSON
  小数位多而先自行取整，也不要降低用户给出的公差。
- 孔的 `through` 可能为 `null`，同时 `through_state` 给出
  `through` / `blind` / `unknown`，`through_label` 给出
  `通孔` / `盲孔` / `未确定`。`unknown` 表示无法可靠判断通盲，不能当成
  盲孔继续钻削；应检查孔两端是否被其他特征遮挡，或明确告诉用户未确定。
- `through` 依据孔两端附近的实际材料判断，不受远处凸台或整体包围盒影响；
  斜孔、台阶板和沉孔均按孔口局部连通性判定。要求通孔而通盲未确定时，
  `check_acceptance` 会返回“未检查”，不会误报通过或未通过。

## check_acceptance 的写法

支持的条件：

- `size`：必须给 `axis`（x/y/z），比较**总体包围盒**在该轴上的长度。
- `object_size`：给 `object` 与 `axis`，比较该对象自身的包围盒尺寸。装配中应
  分别验收每个零件；只有总体尺寸会掩盖单个零件尺寸错误。
- `center_offset`：`between=[对象A,对象B]`，用 `axes`（默认 x/y）和 `value`
  （默认 0）比较两个对象包围盒中心的偏移；用于确认装配对中。
- `hole_diameter`：给 `value` 和可选 `count`（默认 1）、`through`、`depth`、
  `center`、`spacing`；容差默认 0.05。
- `hole_position`：给 `positions`（每项 [x,y,z]）核对孔位，可直接发现阵列漏孔
  或偏移；`diameter` / `through` 可限制匹配的孔。
- `hole_spacing`：比较任意两孔中心距与目标值；`diameter` 可限定孔组。
- `wall_thickness`：读取采样最小壁厚，`mode=exact` 或 `mode=min`；没有测量数据
  时返回“未检查”，不能当作通过。
- `clearance`：`between=[对象A,对象B]`，`mode=gap` 核对最小间隙，
  `mode=overlap` 核对干涉体积；只检查真实存在的对象名。再加 `axis` 与
  `direction=positive/negative` 时核对有向间隙（`positive` 表示 B 在 A 的
  正方向一侧），能区分“盖板在上方”和“盖板在下方”。
- `feature_preserved`：`baseline` 写入修改前的 `hole_count`、`hole_diameters`、
  `cylinder_radii`、`solid_count` 等，参数修改后核对特征是否保持。
- `solid_count` / `object_count`：整数计数。
- `volume`、`area`：总体积/总面积；注意单位是 mm³ / mm²。
- `valid`：布尔有效性。

设计参数引用：

- 任何线性条件都可加 `parameter` 引用会话参数表；`scope` 同时作为目标零件名，
  也可用 `object` 指定目标零件。两者都写时必须一致，否则返回 `invalid_criteria`，
  避免从一个零件取参数却量另一个零件。只写 `object` 时也按该名称匹配参数表行，
  找不到时退回无 scope 的行。带目标零件的 `size` 会自动按该零件的
  `object_size` 验收，不会退回去比较整个装配的包围盒。
- 公差优先级：参数表 `tolerance` > 条件里的 `tolerance` / `tol` > 默认值。
  参数表没有写公差时，调用方给出的公差不会被丢弃。
- 目标零件不存在（名称写错、被合并或未显示）时返回 `not_checked`，不会静默
  退回总体尺寸；先修正对象名再重测。
- 返回的 criterion 带 `origin`，其中 `parameter`、`object`、`parameter_value`
  和 `tolerance_source`（`parameter` / `criterion` / `default`）说明参数、
  目标零件与最终公差的来源；摘要和界面据此展示三者，便于用户核对。

例子：

```json
[
  {"kind": "object_size", "object": "base", "axis": "z", "value": 6},
  {"kind": "center_offset", "between": ["base", "cover"], "axes": ["x", "y"]},
  {"kind": "size", "axis": "x", "value": 40, "tolerance": 0.1},
  {"kind": "hole_diameter", "value": 8, "count": 4, "through": true,
   "tolerance": 0.05},
  {"kind": "wall_thickness", "value": 3, "mode": "min"},
  {"kind": "clearance", "between": ["base", "cover"], "value": 3,
   "axis": "z", "direction": "positive"}
]
```

用设计参数时同时写清目标零件和调用方公差：

```json
[
  {"kind": "size", "axis": "x", "parameter": "length", "scope": "plate",
   "tolerance": 0.2}
]
```

`check_acceptance` 返回的 `summary.text` 是任务级摘要，例如
“2 个 Ø6 通孔：通过；壁厚：通过；孔距=20：未检查（未检查不等于符合要求）”。
用户提示里出现但没有对应 criterion 的尺寸会自动列为未检查；不要删掉这些行，
也不要把“未检查”改写成“通过”。默认容差：尺寸 0.01，孔径/间隙/中心偏移 0.05，
壁厚 0.1，计数/有效性 0。用户给出更松或更紧的公差时按用户的值；没有依据时不要
擅自放宽。

## check_geometry 与 check_dfm

- `check_geometry` 做深度检查：`sound`（布尔参数有效性）、`topology`
  （BRepCheck 错误码）、`self_intersections`（自交）、`boundary_edges`
  （自由边数量）、`overlap`（对象两两干涉体积）。默认只跑 sound + topology；
  这些检查比 `inspect_geometry` 慢，按需选择。
- `sound` 与 `self_intersections` 使用内核 BOP 检查，个别复杂模型上可能运行
  数分钟；工具会在独立进程中执行并在 90 秒后终止，返回 `timed_out`。
  遇到超时不要反复重试，改用 `topology` + `inspect_geometry` + 视图截图判断。
- `check_dfm` 按 `cnc` / `sheet` / `molding` / `printing` 给出 finding，每条带
  `pass` / `fail` / `warning` / `not_checked`。`not_checked` 不是通过；报告时
  必须原样列出。规则是通用经验值，不是车间极限或认证。
- 两者都返回 `model_version`；版本不是最新时先运行，再检查。

## run_fea 的两种模式

- `mode=beam`（默认）是包围盒等效悬臂梁 C3D8，只适合比较载荷/尺寸趋势。
- `mode=part` 才分析真实几何：需要可选 `netgen`（C3D10 网格）和外部 CalculiX
  `ccx`。缺任一项时返回 `available=false` / `not_available`，必须写“未检查”。
- 先用 `list_references` 查看面引用，再把 `study` 传给工具；多对象时省略
  `part` 会分析整个可见装配。

最小 study（尺寸 mm、力 N、压力 MPa、g）：

```json
{
  "fixtures": [{"faces": ["object:bracket/face:3"], "type": "fixed"}],
  "loads": [{"faces": ["object:bracket/face:6"], "type": "force",
             "vector_N": [0, 0, -500]}],
  "mesh": {"size_mm": 2},
  "material": "aluminum",
  "checks": [{"kind": "displacement", "limit_mm": 0.5,
              "faces": ["object:bracket/face:6"]}]
}
```

- `fixtures.type`：`fixed` 或 `roller`。`loads.type`：`force`（`vector_N`）、
  `pressure`（`pressure_MPa`，正值压入表面）、`gravity` / `acceleration`
  （`vector_g`，单位 g，不需要面）。
- 材料可用内置 id（`steel`、`stainless`、`aluminum`、`titanium`、`brass`、
  `abs`、`pla`、`nylon`），或给 `E_MPa`、`nu`、`yield_MPa`、
  `density_t_per_mm3`。多材料装配用 `parts` 按对象指定。
- 装配必须显式给 `connections`：`between` 两个对象，`faces_a` / `faces_b`
  是接触面，生成 `*TIE` 绑定。没有自动接触检测；每个零件都要有绑定路径连到
  固定零件，否则会明确报错。
- 求解成功时读 `max_von_mises_mpa`、`max_displacement_mm`、`safety_factor`、
  `applied_force_n` / `reaction_force_n`、`checks` 和 `findings`。`warning` 不是
  通过；`finding.severity=error` 或 `check.status=fails` 必须报告失败。夹具边、
  绑定边和尖角可能有应力奇异，结果需人工复核。
- 完整模式仍是线性静态小变形分析，不支持接触、预紧、塑性、屈曲、疲劳、热和
  动力学；不要把它描述成认证或完整非线性分析。

## 模型版本

`inspect_geometry`、`check_acceptance` 和导出结果会带 `script_revision`、
`model_revision`、`model_current`、`version_verified`。含义：

- `model_current=false` 或 `model_stale`：当前脚本还没成功运行，界面模型是旧的；
  先 `run_current_script`，再检查。
- `version_verified=false`：没有可核对的成功运行记录；报告里要说明这一点，不能
  当作“已验证”。
- 导出前必须确认版本；导出后再检查一次尺寸，防止导出了旧模型。

## 多轮修改与导出复测

- 只改一个尺寸时用 `edit_code` 精确替换常量，再 `run_current_script`；不要
  `write_and_run` 整份重写，否则孔阵列、圆角、对象名和旧约束容易丢失。
- 每轮至少复核两类要求：本次改动的尺寸，以及不能变的旧约束。尺寸用
  `object_size` / `size`，旧特征用 `hole_position`、`hole_diameter`、
  `feature_preserved`。只检查新尺寸会漏掉“改错对象”或“改长时孔位漂移”。
- 导出前确认 `model_current=true`。交付 STEP 时确认 `export_model` 返回
  `published=true`、`readback.ok=true`，且 `model_version` 对应本次运行。
  用户要求保留具体孔位时，再用 `inspect_document` 复测交付文件里的孔心。

## 视觉检查

- `capture_viewport` 只在模型支持图片输入时把截图给你；否则它只返回路径和说明。
- 截图是诊断材料，不是权威测量：看到孔位不对称、零件悬空、壁厚可疑，都要转成
  数值检查（孔心距、实体数、接触/间隙、壁厚）后再下结论。
- 不要反复截图确认同一件事；一次改动通常一张图足够。

## 报告格式

交付时至少写清：

1. 改了什么、关键尺寸。
2. 跑了哪些检查，实际值是多少，通过还是失败。
3. 哪些要求没有检查、为什么（工具不支持、缺少输入、非视觉模型等）。
4. 仍存在的假设或风险。

示例：

```text
已把支架宽度改为 40 mm，孔径 8 mm，4 个通孔。
验收摘要：4 个 Ø8 通孔：通过；总体X=40：通过；壁厚：通过；孔距=20：未检查（未检查不等于符合要求）。
未检查：孔距（本次没有提供 hole_spacing criterion）；未检查项不等于符合要求。
```
""",
    license="MIT",
    extra={"adapted_from": "text-to-cad inspection-and-validation"},
)

__all__ = ["INSPECTION_SKILL"]
