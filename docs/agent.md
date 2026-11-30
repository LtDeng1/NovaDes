# NovaDes AI CAD Agent

NovaDes 的 AI 助手现在是一个真正调用工具的 CAD Agent，而不是关键词模板。
它通过 OpenAI 兼容的 `/chat/completions` 接口与模型对话，在得到用户授权后
读取/修改编辑器脚本、运行 build123d、读取错误与模型对象并导出模型。

## 架构

```
AIAssistantPanel (Qt view)
        │  submit / cancel / settings
AgentPresenter (Qt bridge)
        │  events ↑        tool calls ↓      approval ↓
AgentController ──────────────── Qt queued signal / threading.Event
        │
AgentRuntime (worker thread, command queue)
        │
AgentLoop ─── OpenAICompatibleProvider (SSE / non-stream)
        │
ToolRegistry ── CAD tools ── CadHost ── NovaDes widgets
```

- `novades/agent/` 是不依赖 PySide6 的领域核心，可用假 provider 和假 CAD host
  单元测试。
- `novades/widgets/ai_agent_controller.py` 负责把工作线程里的工具调用编组回
  Qt 主线程，并把 runtime 事件转成 Qt 信号。
- UI 只消费事件，不直接修改会话状态；模型输出、工具结果和审批都记录在
  `AgentSession` 中。

## 快速开始

1. 打开右侧 AI 助手，点击输入卡上的“配置模型”。
2. 选择服务预设（智谱 GLM、DeepSeek、Qwen、Ollama、OpenRouter）或填写任意
   OpenAI 兼容端点：
   - Base URL，例如 `https://open.bigmodel.cn/api/paas/v4`
   - API Key
   - 模型名称，例如 `glm-5.3`、`deepseek-chat`、`qwen-plus`
3. 点击“测试连接”，保存后即可在输入框描述建模需求。

设置保存在 `~/.novades/agent/config.json`（可用 `NOVADES_AGENT_HOME` 覆盖目录）。
该目录可能包含 API Key、凭据引用与会话内容，请勿复制到仓库中，也不要提交；
仓库内对应的运行时路径（`.novades/agent/`、`.novades/sessions/` 等）已在
`.gitignore` 中排除。
Windows 上保存配置时使用当前用户的 DPAPI 加密 API Key。Linux/macOS 安装可选依赖
`keyring` 后使用系统凭据存储（Secret Service / Keychain），配置文件只保留
`api_key_keyring` 引用；未安装或钥匙串不可用时退回配置文件，并在支持 chmod 的系统
上把文件权限设为 `600`。安装命令：

```bash
pip install "NovaDes[credentials]"
```

冻结版构建如果启用该功能，需要把 `keyring` 及其平台后端一起打包。
旧配置可继续读取，下次保存时迁移。

## 模型接口

任务运行中可打开模型设置，也可选择模型、思考级别或确认方式。每项任务使用
启动时的配置。保存的新设置从下一项实际开始的任务生效，包括已经排队的任务。

只使用 OpenAI 兼容接口的公共子集：

- `POST {base_url}/chat/completions`
- `tools` / `tool_choice: auto`
- SSE 流式响应（`data:`、`[DONE]`）
- 非流式响应的回退
- `reasoning_content` / `reasoning` 增量作为可折叠的「思考」块流式展示，不进入回复正文；思考块用独立的只读编辑器承载长文本，展开时按节流刷新，不会随每个 token 重排整段文字。流式期间只渲染末尾 40,000 字符（超出时带省略提示），结束后或展开已完成块时一次性渲染全文，高度上限 240 px

连接或读取响应流时的网络错误会统一转换为可重试错误，仅在尚未向界面输出正文、思考或工具调用时自动重试；一旦已有可见输出就直接报错，避免重复内容。服务端返回 429 或带 `Retry-After` 的错误时按服务端要求等待（上限 60 秒），而不是固定短退避。

没有 API Key 时不会发送 `Authorization` 头，因此本地 Ollama 可以直接使用。
Anthropic 原生接口、Gemini 原生接口不在支持范围内；请使用它们的 OpenAI
兼容网关。

连接和每个模型都可以声明协议（`protocol`）；当前适配器只实现
`openai`（含 `openai-compatible`、`chat-completions` 等别名）。`model_contract`
在请求前校验协议、Base URL、模型名、上下文窗口与输出上限的组合：不支持的协议
会阻止发送并给出明确提示，输出上限不小于窗口或剩余空间过小会报告 error /
warning，推理强度不在目录中只作为 warning（仍按原值发送）。

## 技能与项目规范

技能按优先级分层加载：内置技能 → 用户级 `~/.novades/skills` → 工作区
`.agents/skills` → `.novades/skills`，同名时后面的根覆盖前面的。技能可以是单个
`<name>.md`，也可以是 `<name>/SKILL.md` 目录；目录内其他文件作为模板/参考资料
列在元数据里，`load_skill` 的 `resource` 参数按相对路径读取，路径被限制在技能
目录内，`..` 或绝对路径会被拒绝。

`SKILL.md` 可以带 YAML frontmatter（`name`、`title`、`description`、`license`、
嵌套 `metadata`）；合法块会从正文中移除并用它覆盖标题和描述，非法块按正文保留。
技能主文档上限 32,000 字符，资源上限 24,000 字符；长文档可用
`load_skill(section="检查")` 只读取某个标题及其子章节。内置指南技能包括
`model_contract`、`inspection`、`snapshot_review` 和 `manufacturing`。

项目规范先找工作区中的 `NOVADES.md`、`.novades/instructions.md`、`AGENTS.md`
（第一个生效），都没有时使用用户级 `~/.novades/instructions.md`。每份规范快照
带有 `scope`、内容 `hash` 和 `mtime`；会话保存上次看到的 hash，下一次运行发现
内容变化时会发出 `instructions.changed` 事件，并在系统提示中加入警告，避免模型
继续沿用旧规则。

## 工具与风险等级

| 工具 | 作用 | 风险 |
| --- | --- | --- |
| `get_workspace_state` | 脚本、错误、对象、工作区快照 | 只读 |
| `get_editor_code` | 读取完整编辑器脚本 | 只读 |
| `get_runtime_error` | 读取最近一次错误与行号 | 只读 |
| `get_model_objects` | 读取模型树对象 | 只读 |
| `list_files` / `read_file` / `search_text` | 浏览工作区文本文件 | 只读 |
| `write_code` | 写入脚本但不运行 | 写入 |
| `write_and_run` | 写入并立即渲染 | 执行 |
| `run_current_script` | 运行当前脚本 | 执行 |
| `write_text_file` / `edit_text_file` | 在工作区整体写入或精确编辑文本文件 | 写入 |
| `read_artifact` | 分段读取因过大而落盘的完整工具结果 | 只读 |
| `inspect_geometry` | 测量对象/装配的包围盒、带符号体积、面积、有效性、圆柱半径与内外翻转 | 只读 |
| `check_acceptance` | 按带容差的 criteria 核对孔径、数量、总体尺寸等验收条件 | 只读 |
| `check_geometry` | 深度检查布尔有效性、拓扑错误、自交、自由边和对象间干涉体积 | 只读 |
| `check_dfm` | 按 CNC/钣金/注塑/3D 打印规则输出 pass/fail/warning/not_checked finding | 只读 |
| `scaffold_project` | 创建 `src/`、`tmp/`、`STEP/` 等标准项目目录与起始脚本，只补缺失项 | 写入 |
| `export_drawing` | 生成工程图 PDF：视图/纸张/比例、中文标题与注释、尺寸/公差、孔标注、中心线、剖视剖面线与 GD&T | 写入 |
| `inspect_document` | 导入工作区 STEP/BREP/STL 并测量，复用进程内文档缓存，不修改模型树 | 只读 |
| `list_references` | 列出对象与面的稳定引用、几何指纹和质心，供后续匹配 | 只读 |
| `run_fea` | 可选线弹性 FEA：等效悬臂梁趋势检查，或 netgen C3D10 零件/绑定装配 study；缺少依赖时返回 not_available | 执行 |
| `capture_viewport` | 将 3D 视口保存为 PNG，可选相机预设、显示模式和 fit | 只读 |
| `list_checkpoints` / `restore_checkpoint` | 查看或恢复脚本与项目文件检查点；恢复默认立即运行 | 只读 / 写入 |
| `export_model` | 导出 step/stl/brep/gltf/svg/dxf/pdf；pdf 使用默认四视图工程图 | 写入 |

所有文件读写都被限制在脚本所在目录（未保存脚本时是当前工作目录）。覆盖已有
文件前必须先 `read_file`（或提供读取时返回的 `file_revision`）；写入使用临时
文件原子替换，并在修改前保存快照。脚本编辑和项目文件修改共享同一个运行检查点，
`restore_checkpoint` 会把主脚本和相关辅助文件一起回退，并默认立即重新运行恢复后
的脚本，让对象树和画布与脚本一致。传 `rerun=false` 时只恢复不运行：结果携带
`model_stale: true`、`model_version` 和 `hint: run_current_script`，状态栏同时提示
“当前预览属于旧版本”；重新运行失败时返回 `ok=false`、`error=rerun_failed` 和
`hint: fix_script_then_run`，重新运行被用户停止时返回 `error=cancelled` 并提示重新
运行当前脚本。`last_success_revision` 只会被真实渲染更新，所以未
重新运行或运行失败时，后续检查和导出仍会按模型版本拦截。用户在其他程序中改过的
文件不会被静默覆盖，恢复时也会作为冲突保留。导出路径也必须位于该工作区内。
脚本在 NovaDes 进程内执行，和 F5 渲染拥有相同能力。

每个工具还声明自己的执行通道：编辑器、视口、脚本运行和检查点操作留在 Qt 主
线程；文件读取、搜索、工作区写入、技能加载和 artifact 读取在 Agent 工作线程
执行；几何检查和模型导出先在主线程抓取模型树/路径快照，再交给独立的 CAD 执行
线程计算和写文件。调度器按声明分派，不根据工具名猜测通道。同一个 `ToolContext`
携带调用身份、取消事件和日志信息贯穿所有通道；工作线程需要触碰控件时（例如
记录文件检查点）通过 `ctx.ui_call` 回到主线程，超时会明确报错而不是在后台线程
直接操作 Qt。

工具结果超过其输出上限时不会被直接切断：完整内容保存到
`~/.novades/agent/artifacts/<session_id>/`，模型收到一份有效 JSON，包含结果状态
（`ok` / `status`）、关键字段（测量值、revision、错误和行号等）、`preview`、
`truncated: true` 以及 `artifact` 引用。需要完整 traceback、对象清单或几何检查
报告时，模型调用 `read_artifact`，按字符 `offset` / `limit` 分段读取，而不必把
整份结果重新写入上下文。artifact 可能包含脚本、对象和错误信息，请像保护会话
目录一样保护该目录。

## CAD 验收与模型版本

`NovadesCadHost` 监听 `debugger.sigRendered`（F5 与 Agent 运行共用），记录最近
一次成功渲染时的脚本 revision、成功运行次数与时间。`inspect_geometry` 和
`check_acceptance` 返回的 `model_version` 包含 `script_revision`、
`model_revision`、`model_current`、`version_verified`、`successful_runs` 与
`successful_at`；`get_workspace_state` 也会报告 `last_success_revision` 和
`differs_from_last_success`，检查结果因此能对应到具体哪次成功运行。

导出前会核对脚本与模型版本：`export_input` 在抓取对象前比较当前脚本与最近成功
渲染的 revision，确定不一致时返回 `model_stale`（含两个 revision 和
`hint: run_current_script`），不写文件。尚未记录成功渲染的模型（例如导入或恢复
的工程）允许导出，但结果标记 `version_verified: false`，不会假装版本检查通过。

`check_acceptance` 把用户要求转成带容差的 criteria 数组。每项 `kind` 可以是
`size`（需 `axis=x/y/z`）、`hole_diameter`、`solid_count`、`object_count`、
`volume`、`area` 或 `valid`；`value` 是目标值，`tolerance` 是绝对容差（尺寸
默认 0.01，孔径默认 0.05，数量和有效性默认 0），孔径还可用 `count` 要求至少
匹配的内孔数量，`count_mode=exact` 可要求精确数量。可通过 `center`、`spacing`、`depth` 和 `through` 进一步检查。其中 `spacing` 核对匹配孔中是否存在符合容差的孔对。工具复用几何检查快照，返回逐项 `actual` / `passed` /
`detail`、`failures`、`totals` 和 `model_version`；任一条件不满足时
`is_error=true`，模型不能把失败说成通过，参数不合法则在测量前返回
`invalid_criteria`。

`capture_viewport` 在 Qt 主线程重绘视口并调用 OCCT `Dump` 保存 PNG，路径限制
在工作区内且只接受 `.png`（省略时写 `viewport.png`）。只有模型声明支持图片
输入（`supports_vision`）时，截图才会附加到下一轮请求；否则工具只返回文件路径
和文字说明。OpenAI 兼容协议的 `tool` 消息不能携带图片，循环会在整个工具批次
结算后追加一条合成用户消息来传递截图，只保留最新两张，旧截图不会重复发送。

## 任务完成契约

模型停止调用工具不再等同于任务完成。只要本轮通过 `write_code`、`edit_code`、
`write_and_run` 或恢复检查点实际改动了模型，循环就用真实工具证据核对三项独立
状态：

- **生成成功**：最近一次运行成功，且运行时的脚本 revision、当前编辑器 revision
  与 `last_success_revision` 一致；运行后脚本又被修改会标记为“模型版本不一致”。
- **几何通过**：对当前 revision 调用 `inspect_geometry` / `check_geometry`
  （没有专门检查时，`check_acceptance` 的 `totals.valid` 可作为回退），且没有
  finding、错误或截断；报告的 `model_version` 必须 `version_verified` 且
  `model_current`。
- **用户约束通过**：用户提示中提取到尺寸，或本轮已经调用过 `check_acceptance`
  时，验收必须通过且对应当前 revision；用户没有给出可验收条件时该状态为
  “不适用”。

三项都通过才发出 `run.completed`，通知文本为
`任务完成 · 生成成功 · 几何通过 · 用户约束通过`（不适用项显示“不适用”）。
三项状态分别保存在结果的 `completion.generation` / `geometry` / `constraints`
中，不会合并成一个布尔“成功”。

未通过时，循环先注入一次隐藏的修复指令（消息带 `hidden` 标记，聊天历史和会话
重放都不显示），发出 `completion.incomplete` 并继续本轮；模型再次停止后仍不满足
时，以 `status=incomplete` 结束并发出 `run.incomplete`。任务栏显示“未完成”
（空心警示圆点），聊天区列出具体缺项并提示“请继续修复，完成前不要导出或宣称
成功”。`run.incomplete` 是终态但不是运行失败：没有异常，模型文字仍保留，只是
没有通过完成契约。

仅聊天、解释、只读检查（没有实际改动模型，包括被用户拒绝的写入）不触发该契约；
即使验收失败也只记录状态，不会阻止本轮结束。

## 工程图、文档缓存与可选分析

`export_drawing` 生成一页矢量 PDF：`front` / `top` / `right` / `iso` 正交或
等轴测投影，`paper=a4|a3`，`scale=0` 时统一自动缩放，可选隐藏线（虚线）和
总体尺寸。它沿用 `export_model` 的文档/版本/路径检查，所以 `model_stale` 时
不会写出旧模型。PDF 默认使用 ReportLab 和内置的 OFL Noto Sans SC 静态字体，
标题、注释、标题栏和标注可包含中文；ReportLab 或内置字体缺失时回退到
ASCII-only 的 Helvetica 写入器，并拒绝包含非 ASCII 字符的请求。

`notes` / `general_tolerance` 写入右侧 NOTES 列；`part_number` / `material` /
`revision` 写入标题栏。`dimensions` 接受 `{view, from:[x,y,z], to:[x,y,z],
offset, label?, tolerance?}`；`offset` 是图纸上的尺寸线偏移（pt），尺寸值按
投影模型长度计算。`hole_callouts` 从内部完整圆柱面提取孔并按尺寸分组（默认
关闭），`center_marks` 画孔中心线/中心标记（默认关闭），
`hole_tolerance` / `overall_tolerance` 追加到相应标注。`sections` 接受
`{view, offset, label?, hatch_spacing?}`，`offset` 是模型毫米的剖切平面位置，
`hatch_spacing` 是图纸上的剖面线间距。`gdt` 接受特征控制框或基准符号：
`{type:'feature_control|datum', view, at:[x,y,z], leader_to?:[x,y,z], symbol?,
tolerance?, datums?, datum?}`，`at` 是框/基准符号锚点，`leader_to` 是引出线
目标；支持 `flatness`、`straightness`、`circularity`、`cylindricity`、
`position`、`concentricity`、`symmetry`、`parallelism`、`perpendicularity`、
`angularity`、`profile_line`、`profile_surface`、`runout`、`total_runout`。
符号由矢量路径绘制，不依赖字体缺字。尺寸、孔、公差和 GD&T 只支持
`front` / `top` / `right`；孔提取只认内部完整圆柱面，圆角、部分圆柱和非圆柱
孔不会被猜测为孔。这些标注仍然是辅助制图信息，不是经过标准校验的正式施工图。
`export_model` 也接受 `pdf`，使用默认四视图。

`inspect_document` 读取工作区内的 STEP/STP、BREP 或 STL，不把对象加入模型树。
文档缓存以 `解析路径 + 文件大小 + mtime` 为键，最多保留 8 个条目；文件被外部
修改后自动失效，返回 `cache_hit`、`cache_key` 和几何报告。导入失败、后缀不支持
或超过 64 MB 会返回明确错误，不会静默按空模型检查。

`list_references` 为每个对象和面生成 `object:<name>` / `object:<name>/face:<n>`
引用以及几何指纹（面类型、面积、质心、法向）。脚本可通过 `show_object(..., object_id="base")` 持久指定对象 ID。有限元和工程图可传 `expected_model_revision` 校验引用所属版本。未改动的模型重新运行后引用保持
稳定；参数修改后可按指纹或最近几何匹配，但这不是拓扑命名系统，匹配结果需要
结合当前几何确认。

`run_fea` 有两种模式。`mode=beam`（默认）把零件包围盒当作等效悬臂梁，生成
C3D8 网格、固定一端并施加端部点载荷，只适合比较载荷/尺寸趋势。`mode=part`
是完整零件或绑定装配的线弹性静力分析：

- **网格**：netgen 二次四面体 C3D10，尺寸由 `study.mesh.size_mm` 指定。netgen
  是可选依赖，并在独立子进程运行，避免其自带 OCC 与 NovaDes 的 OCP 版本冲突；
  打包版用 `NOVADES_NETGEN_PYTHON` 指向带 netgen 的 Python。缺少 netgen 时
  返回 `available=false` / `not_available` 和安装提示；源码安装可执行
  `pip install -e ".[fea]"`。
- **study 输入**：JSON 对象、JSON 字符串或工作区内的 `.json` 文件；相对路径按
  工作区解析，工作区外的文件会被拒绝。
- **约束与载荷**：`fixtures` 用稳定面引用指定 `fixed` 或 `roller` 面；`loads`
  支持面力 `force`（`vector_N`）、压力 `pressure`（`pressure_MPa`，正值压入
  表面）以及 `gravity` / `acceleration`（`vector_g`，单位 g）。面力按二次三角形
  一致节点力分配，体载荷按单元体积和材料密度计算。
- **材料**：`novades/assets/fea/materials.json` 内置 steel、stainless、
  aluminum、titanium、brass、ABS、PLA、Nylon；也可在 `material` 或按零件的
  `parts` 中直接给出 `E_MPa`、`nu`、`yield_MPa`、`density_t_per_mm3`。单位为
  mm、N、MPa、t/mm³。
- **装配**：多个对象分别划网格后，用显式 `connections` 的 `faces_a` /
  `faces_b` 生成 CalculiX `*TIE` 绑定；不做自动接触检测，也不支持滑动、摩擦
  或分离。每个零件必须通过绑定路径连接到固定零件。
- **结果**：`max_von_mises_mpa`（节点平均）、`max_von_mises_gauss_mpa`
  （积分点峰值）、`max_displacement_mm`、`safety_factor`、外力/反力平衡、
  逐零件记录、`checks` 和 `findings`。`checks` 可要求应力检查或带 `limit_mm`
  的位移检查；反力不平衡或缺少结果块的求解会报错，不会标记为通过。

没有求解器时同样返回 `available=false` / `not_available`，但保留已写出的
`.inp` 文件。完整模式仍是线性静态首轮工程校核：小变形、各向同性线弹性，不
支持接触、预紧、塑性、屈曲、疲劳、热和动力学；夹具边、绑定边和尖角可能出现
随网格细化的应力奇异，结果必须人工复核，不能替代认证分析。

### WSL 求解器插件

求解器清单不随安装包提供，在「插件技能 → 导入本地求解器」中导入：CalculiX 选择
`ccx`（或启动器）可执行文件，NovaSim（src2）选择 `sph` 可执行文件。插件写入
`~/.novades/solvers/<种类>/plugin.json`，出现在「个人」分段；求解器通过 WSL
读写 Windows 工作区中的同一份输入和结果。

- **CalculiX** 供 `run_fea` 的 `beam` 和 `part` 模式使用。它在所选 WSL 发行版中
  依次尝试 `NOVADES_CCX`、Linux PATH 中的 `ccx` 和插件登记的路径。
  Ubuntu 可用 `sudo apt install calculix-ccx` 安装发行版软件包。
  `NOVADES_CCX_WSL_DISTRO` 指定发行版，省略时使用 WSL 默认发行版。
- **NovaSim**（src2 求解器）供 `run_sph` 和 `start_sph_job` 使用。向导登记所选的
  `sph` 二进制；手写清单仍可用 `solver_root` 指向 src2 根目录，NovaDes 按其下的
  `release/<backend>/<precision>/sph` 查找，一个插件覆盖全部构建。
  `backend` 可选 `cpu`、`cpu-gpu`、`mpi`，`precision` 可选 `single`、`double`。
  可用 `NOVADES_SPH_ROOT` 覆盖 src2 根目录，`NOVADES_SPH` 可指定单个二进制，
  `NOVADES_SPH_WSL_DISTRO` 指定 SPH 使用的发行版。

工具的显式 `solver` 参数优先。停用插件会移除其发现候选，工具仍可使用显式配置
及原有后备路径。外部求解器调用沿用工具审批。求解器属于本机依赖，安装包不包含
求解器清单或二进制。

## 长任务与可观测性

一次运行同时受墙钟时间（`max_run_seconds`，默认 1800 秒）、累计 token
（`max_run_tokens`，默认 2,000,000）和工具步数（`max_steps`）约束。token 统计按
计费量计算：供应商返回 prompt 缓存字段时，缓存命中按 10% 权重计入，缓存写入和
未命中按全价计入；没有缓存字段的供应商仍使用原始总量。单次请求的输入预算由
`max_context_chars`（默认 120,000 字符）限定，它只约束系统提示、工具声明和历史
消息的字符总量，不再连坐输出上限：请求里的 `max_tokens` 按模型声明的窗口推导
（默认取窗口的三分之一，且不超过配置的 `max_tokens`），所以 120k 字符的工作集
不会再把 256k 的输出上限压到 10k。未声明窗口时退回旧的保守切分（120k 字符既是
输入也是整个请求）。压缩在消息预算的 75% 处提前触发。收到
`finish_reason=length` 且没有正文和工具调用时，即使服务商没有返回思考内容，
NovaDes 也会在剩余任务预算内最多重试三次。它先降低思考级别，最后一次省略
思考级别字段，并只让模型推进一个步骤。每次用量都计入长任务预算。
长度恢复未成功，或时间、token 达到上限时，暂停状态
（原因、用量、步数、计划进度）写入会话的 `budget_stop`，同时发出
`run.progress`（`stage=paused`）和可重试的 `run.failed`，界面退出忙碌状态。用户
再次发送“继续”时，系统提示会包含上次暂停的用量与恢复指引（先重新读取工作区，
再从计划中未完成的步骤继续），任务正常完成后清除 `budget_stop`。

每次运行产生一份 trace：模型请求、工具调用、脚本/导出子进程和会话落盘各记录
一个 span，事件流在运行结束时发出 `trace.summary`，包含 `provider` / `tool` /
`subprocess` / `storage` 各阶段的耗时合计与错误计数。事件日志回答“发生了什么”，
trace 回答“时间花在哪里”。

输入框旁的上下文读数对应当前模型最近一次准备的请求。发送前显示输入估算，服务商
返回输入用量后更新为该请求的实测值。悬浮提示同时列出输入估算、对话压缩阈值和输出
预留。文本按 4 字符估算 1 token，图片按每张 1,024 token 预留，服务商实际用量可能
不同。图片超过剩余预算时优先保留较新的附件。思考重试的累计用量计入长任务预算，
下一次压缩只参考最近一次请求的单次输入用量。

## 审批模式

输入卡上的开关沿用原有语义：

- **变更前确认**（默认）：读取工具直接执行；写入/执行工具弹出审批对话框，
  显示脚本 diff 或导出路径，用户允许后才执行。
- **直接自动应用**允许一般变更直接执行。运行 CAD Python、启动求解器和破坏性操作始终要求确认。生成脚本的进程只继承必要的系统环境变量。

### 生成脚本的沙箱

配置项 `script_sandbox`（环境变量 `NOVADES_SCRIPT_SANDBOX` 优先）控制脚本子进程的隔离级别：

- `off`（默认）：仍以桌面用户的文件权限运行，可读写该用户可访问的路径并访问网络；结果中 `sandbox.backend` 为 `none`，状态行显示“无隔离”。
- `best-effort`：有后端就启用。Linux 使用 `bwrap`，macOS 使用 `sandbox-exec`。Windows 配置 WSL CAD 后使用 WSL 内的 bubblewrap；未配置时使用 Job Object 进程树收敛，文件和网络权限不受限制。
- `required`：无文件隔离后端时拒绝启动脚本。Windows 的 Job Object 不满足该模式。配置的 WSL CAD 后端不可用时，执行失败并保留错误信息。

每次运行结果的 `sandbox` 字段包含 `mode`、`backend`、`file_isolation`、`network` 和 `warnings`，成功状态行会显示“沙箱 bwrap / sandbox-exec”或“无隔离”。`best-effort` 在后端准备失败时记录 warning 并按无隔离运行；`required` 不会静默降级。设计和各平台验证矩阵见 `docs/sandbox-design.md`。

拒绝后模型会收到一条工具错误结果，并被要求询问用户如何调整，不会假装成功。

Windows 源码运行版可配置 WSL 2：在可信发行版中安装 `/usr/bin/bwrap` 和带
`build123d` 的 Linux Python 环境，设置 `NOVADES_WSL_CAD_DISTRO` 为发行版名，
`NOVADES_WSL_CAD_PYTHON` 为该环境的 Linux 绝对路径（例如
`/opt/novades/bin/python`），然后设置 `NOVADES_SCRIPT_SANDBOX=required`。
脚本执行审批会展示工作区、脚本目录和计划使用的隔离方式。

## 自动化任务

NovaDes 打开时，每 5 秒检查已启用的计划。Agent 忙碌或编辑器有尚未保存到文件的修改时，
到期任务等待空闲。多次错过的触发合并为一次。每次运行在指定工作区新建任务，保留
现有工具审批设置。运行记录由 Agent 事件更新，并保留相应会话和运行 ID。

## 会话与日志

- 会话保存在 `~/.novades/agent/sessions/<session_id>.json`，启动时自动恢复最近
  一次会话；标题栏的扫帚按钮开启新会话。
- 事件日志（运行状态、模型增量、工具调用/结果、审批）随会话保存，便于排查。
- 会话文件可能包含脚本、读取过的文件内容和工具输出，请像保护工程文件一样保护
  该目录。
- 一次任务最多 24 个工具步（设置中可调），上下文按字符预算裁剪，并保证不会把
  孤立的 tool 消息发给模型。

## 环境变量

| 变量 | 用途 |
| --- | --- |
| `NOVADES_AGENT_HOME` | 配置与会话目录 |
| `NOVADES_AGENT_BASE_URL` | 覆盖 Base URL |
| `NOVADES_AGENT_MODEL` | 覆盖模型名 |
| `NOVADES_AGENT_API_KEY` | 覆盖 API Key |
| `OPENAI_API_KEY` | 未设置上一项时的 Key 回退 |
| `NOVADES_AGENT_STREAM` | `0/false` 关闭流式 |
| `NOVADES_AGENT_APPROVAL_MODE` | `ask` / `auto` / `plan` |
| `NOVADES_SCRIPT_SANDBOX` | `off` / `best-effort` / `required`，覆盖 `script_sandbox` |
| `NOVADES_CCX` | 可选 CalculiX `ccx` 可执行文件路径或名称 |
| `NOVADES_NETGEN_PYTHON` | 可选：运行 netgen 网格子进程的 Python（打包版必填） |

## 测试

```bash
python -m pytest tests/agent -q
```

测试使用脚本化的假 provider 和假 CAD host，不访问网络，也不需要启动 Qt。
Qt 侧的控制器/审批流程可以通过 `QT_QPA_PLATFORM=offscreen` 做冒烟测试。

真实模型服务的 live 冒烟测试默认跳过；配置好端点后显式开启（会发送真实请求并消耗
token）：

```bash
NOVADES_LIVE_TEST=1 python -m pytest tests/agent/test_live_provider.py -q
```

覆盖非流式、流式、工具调用，以及一次带假 CAD host 的 `AgentLoop` 往返。

无头模型语料评测：

```bash
python -m evals.run_models --deep
python -m evals.run_models --filter bracket --json
```

`evals/models/` 中的每个脚本都通过真实的子进程执行，BREP 导入回来后用
`describe_objects` 测量，再按 `evals/models.json` 的 criteria 逐项验收；
`--deep` 追加布尔有效性与拓扑检查。退出码 0 表示所选模型全部通过。runner 不
导入 Qt，也不接触用户会话，清理每次运行留下的临时目录。

可在 AI 输入框的添加菜单中打开「编辑设计参数」，查看或调整会话中的零件、尺寸、单位和公差。来源列区分建模需求和手工编辑。保存后的参数会进入下一轮建模提示。选择「保存并重建」可提交一次改型和验收任务。`check_acceptance` 可以通过 `parameter` 和 `scope` 直接使用参数表的尺寸和公差。

真实闭环 Agent 能力评测（会调用真实模型并消耗 token，必须显式加 `--live`）：

```bash
python -m evals.run_agent_eval --dry-run
python -m evals.run_agent_eval --live --models model-a,model-b --seeds 0,1
python -m evals.run_agent_eval --live --replay ~/.novades/agent_evals/<run>/samples/.../replay.json
```

评测走与桌面应用相同的 `AgentLoop`、默认工具注册表和审批/取消路径，只把 Qt host
换成隔离的 `EvalCadHost`：脚本仍通过 `run_script_process` 子进程执行，BREP 导入
回来后由 `describe_objects`、`parse_criteria` / `evaluate_acceptance`、布尔与拓扑
检查独立测量。`--seeds none` 表示不向端点发送 `seed` 字段；`--vision` 用于把当前
端点上的所有评测模型按支持图片输入处理。模型看不到验收条件：`evals/prompt_cases.json` 只含提示词、来源脚本
和参考资产，验收条件在 `evals/prompt_acceptance.json`，只在运行结束后读取。

案例覆盖尺寸与模糊尺寸、局部修改、装配间隙、钣金、失败修复、取消恢复和视觉参考。
每个“模型 × 案例 × 种子”样本报告首次通过、修复后通过（独立验收失败后注入一次
修复提示）和最终通过，并统计工具步数、token、耗时和取消恢复率；`report.json`
按案例和模型分组。通过与否以独立几何/验收结果为准，`run.status`（completed /
incomplete / cancelled / failed）和完成契约仍逐样本记录，但不会因为模型说“完成”
就判定通过。首次通过率不计强制取消样本，取消恢复率单独统计；取消案例在首次工具
结果后触发取消，再用同一会话恢复。产物目录默认在 `~/.novades/agent_evals/<时间戳>/`，每个样本保存
对话、事件、trace、运行结果、最终脚本、几何/验收报告、模型版本和截图；失败样本在
`failures.json` 中列出，并附带 `replay.json`（含提示词、来源、验收条件、资产、模型
和种子）供一键复放。未加 `--live` 时只打印计划并退出，不会发送网络请求。

`evals/models.json` + `evals/run_models` 仍是 CAD 内核回归测试，只验证固定脚本能否
被正确执行和测量，不与模型能力评测混用；502 项离线测试通过也不代表真实模型建模
成功率已得到验证。旧入口 `evals.run_prompt_eval` 已弃用并转调新评测，不再保留
“直接让模型返回完整 Python”的旁路。

## 已知限制

- 模型必须支持 function/tool calling；不支持工具调用的模型只会聊天，无法改
  CAD。
- 仅当所选模型声明支持图片输入时，用户附件和 `capture_viewport` 截图才会作为
  图片发送；文本模型只能收到路径和文字说明。
- 脚本执行是同步的，复杂模型运行期间 UI 会短暂停顿（与 F5 渲染一致）。
- 工程图自动孔标注只认内部完整圆柱面，剖视只是单个半空间直切（不生成阶梯剖/
  旋转剖），公差和 GD&T 也需要人工复核；输出不是经过标准校验的施工图。
- `run_fea` 的完整模式需要可选 netgen 和外部 CalculiX；缺少任一项时只能写
  “未检查”。即使两者齐全，它仍是线弹性小变形首轮校核，不覆盖接触、预紧、
  塑性、疲劳、热和动力学，也不能替代认证分析。
- 审批对话框不支持“本会话内始终允许此工具”，每次都会询问，避免权限漂移。
