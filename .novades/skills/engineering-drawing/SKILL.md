---
name: engineering-drawing
title: 工程图 PDF 交付
description: 出工程图、加工图、带尺寸三视图或剖视 PDF 时使用。确认出图对象、视图、尺寸、公差与模型版本，调用 export_drawing，并核对标注和版面。
metadata:
  adapted_from: text-to-cad engineering-drawing workflow
---

# 工程图 PDF 交付

| 用户需求 | 从这里开始 |
| --- | --- |
| 给现有零件出三视图或加工 PDF | 确认模型树中的出图对象，用 `inspect_geometry` 测量，再调用 `export_drawing` |
| 标注孔、局部尺寸、剖面或形位公差 | 先确认特征位置、基准和公差来源，再读 [参数示例](references/tool-inputs.md) |
| 同一模型修订后重新出图 | 核对旧图与新模型版本，用原图的要求检查本次修改，输出到独立文件 |

## 出图前

1. 读 `get_workspace_state` 和 `inspect_geometry`，确认当前显示对象、实际尺寸与模型版本。脚本已经修改且模型过期时，先用 `run_current_script` 重建，再重新测量。
2. 确认工程图是单件还是装配。当前 `export_drawing` 没有按名称选件的参数。以导出快照中的对象为出图范围。如果范围与用户要求不符，先核对视口对象再导出。
3. 对明确要求的孔径、数量、外形和位置用 `check_acceptance` 检查。对几何有效性有疑问时用 `check_geometry`。保留实际测量与用户指定尺寸，两者不一致时报告差异。
4. 记录尺寸及其来源。材料、公差、形位要求和基准只采用用户要求或可追溯的项目规范。未知项用名义尺寸出草图，并把待确认项写在交付说明里。

## 导出

- 用 `export_drawing` 生成 PDF，传入当前 `model_version.model_revision` 作为 `expected_model_revision`。遇到 `reference_model_changed` 时重新测量和选点。
- 按特征选 `front`、`top`、`right` 和可选的 `iso`，密集图纸可用 A3。通常用 `scale=0` 自动排版。必须使用固定比例时，把裁切与图框覆盖列为复核项。
- 为草图和改版使用工作区内不同的 PDF 路径。导出前用 `list_files` 核对目标路径，保留上一版。使用现有写入审批。
- 需要显式尺寸、剖视或 GD&T 时，用 `load_skill` 的 `resource="references/tool-inputs.md"` 读取字段和示例。

## 每次改动后的检查

| 改动 | 查看证据 |
| --- | --- |
| 修改零件或几何尺寸 | 重测对应几何，核对返回的模型版本与当前版本，重新导出 |
| 增加孔、手工尺寸或剖视 | 对照实际孔特征及 `hole_features`、`hole_callout_count`、`explicit_dimension_count`、`section_count`、`gdt_count`。预期标注缺项时找出原因 |
| 修改纸张、比例、标注偏移或图签 | 打开实际 PDF，检查图框裁切、视图和文字遮挡、标注引线以及中文显示；有问题时调整后复核 |

返回 `ok=true`、`path` 和正的 `bytes` 表明 PDF 已生成。版面复核仍需查看实际 PDF。Agent 的 `capture_viewport` 只查看模型视口。如果当前环境无法查看 PDF，把版面和标注遮挡标为「待人工复核」。

## 交付

给出 PDF 路径、对象范围、模型版本、视图和纸张、实际检查过的关键尺寸，以及未确认的公差或标注。需要制造放行时，说明还需完成的图纸复核。
