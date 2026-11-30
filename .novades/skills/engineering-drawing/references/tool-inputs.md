# 工程图工具参数

## 三视图请求示例

以下是 `export_drawing` 的请求示例。把示例版本换成本次模型的真实版本，文件名换成尚未占用的交付路径。

```json
{
  "path": "out/bracket-rev-a.pdf",
  "expected_model_revision": "REPLACE_WITH_MODEL_REVISION",
  "title": "安装支架",
  "paper": "a4",
  "scale": 0,
  "views": ["front", "top", "right"],
  "include_hidden": true,
  "include_dimensions": true,
  "center_marks": true,
  "hole_callouts": true
}
```

## 专用标注

- `dimensions` 的 `from` 和 `to` 是模型坐标中的三维端点，单位为 mm。工具在指定视图上测投影距离。未指定 `label` 时使用测得的投影尺寸。用 `tolerance` 传已确认的公差字符串。端点投影重合会略过此标注。
- `sections` 的 `offset` 是模型坐标下的剖切偏移，单位为 mm。选中的 `view` 也要在 `views` 中。单个视图使用一道直切剖面。
- `gdt` 可用 `type="datum"` 标注已确认的基准，或用 `type="feature_control"` 和 `symbol`、`tolerance`、`datums` 生成公差框。给出 `at`，需要引线时指定 `leader_to`。端点都用三维模型坐标。
- 显式尺寸、孔标注和 GD&T 使用 `front`、`top` 或 `right`。等轴视图适合示意。
- `general_tolerance` 供图纸注释使用，`overall_tolerance` 和 `hole_tolerance` 分别供总体尺寸和孔标注使用。确认每种公差适用范围后再填写。

## 复核实际文件

核对图框、视图方向、比例、标注落点、通孔或盲孔状态、剖切位置、公差与图签。图纸中出现的文字与计数均应对应当前导出范围。自动识别没有覆盖的特征需要用实测证据和人工复核确认。
