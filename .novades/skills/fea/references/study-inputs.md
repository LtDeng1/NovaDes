# FEA 研究参数

## 单件请求示例

以下是结构化参数示例。面编号、版本、材料、载荷和位移限值均需换成当前任务实际值。选择范围中的 `part` 是模型树对象名。

```json
{
  "mode": "part",
  "part": "beam",
  "expected_model_revision": "REPLACE_WITH_MODEL_REVISION",
  "study": {
    "fixtures": [
      {"faces": ["object:beam/face:5"], "type": "fixed"}
    ],
    "loads": [
      {"faces": ["object:beam/face:6"], "type": "force", "vector_N": [0, 0, -100]}
    ],
    "mesh": {"size_mm": 8},
    "material": "steel",
    "margin": 2,
    "checks": [
      {"kind": "stress", "label": "应力检查"},
      {"kind": "displacement", "limit_mm": 0.5, "faces": ["object:beam/face:6"], "label": "加载面位移"}
    ]
  }
}
```

## 载荷、连接与检查

- `fixtures[].type` 支持 `fixed` 和 `roller`。滚动支承约束面法向位移，平面内仍可滑动。
- `force` 使用 `faces` 和 `vector_N`，力向量是所选面共同承担的总力。`pressure` 使用 `faces` 和 `pressure_MPa`。均匀正压力指向表面内部。`gravity` 与 `acceleration` 使用 `vector_g`，不选择面。
- 装配可用 `parts` 按零件名或引用分别设置材料。每个 `connections` 条目填写 `between`、`type="bonded"`、`faces_a` 和 `faces_b`。依据实际界面选面，并保留合适的 `contact_tolerance_mm`。
- `checks` 至多包含一个 `stress`。位移检查用 `limit_mm`，省略 `faces` 时覆盖整个模型。`margin` 是目标安全裕量，低于目标可能产生 `low_margin` 警告。
- 对比用明确的 `mesh.size_mm`。把两版选面映射和边界条件写入报告。如果同时改变了网格策略，分别说明工况变化和网格变化。

## 读取结果

从返回的 `max_von_mises_mpa`、`max_von_mises_gauss_mpa`、`max_displacement_mm`、`safety_factor` 和 `parts` 读取实测结果。用 `checks` 与 `findings` 解释每项判断。结果未算出时提供实际错误、安装提示或已生成的 `deck`，标为「未检查」。
