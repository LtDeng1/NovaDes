# 生成脚本的操作系统级隔离设计

状态：Linux（bwrap）、macOS（sandbox-exec）和 Windows 源码运行版（可选 WSL 2
bubblewrap）已接入。Windows 原生路径使用 Job Object 进程收敛。实现见
`cq_editor/agent/sandbox.py`、`sandbox_linux.py`、`sandbox_macos.py`、
`sandbox_windows.py`、`sandbox_wsl.py` 和 `cad_process.py`。

## 1. 背景与现状

当前 `cq_editor/agent/cad_process.py` 为每次脚本执行做了这些事：

- 启动独立子进程，主进程只轮询取消标志和超时；
- 清洗环境变量，不把 provider 凭据和任意应用配置传给脚本；
- 使用独立的临时目录存放请求、响应、stderr 和 BREP；
- 超时后先终止、再强杀。

这些措施解决的是故障隔离和取消传播，不是安全边界。生成脚本仍以桌面用户身份运行，可以：

- 读取该用户能访问的任意文件（SSH 私钥、浏览器数据、工程目录外的文件）；
- 写入该用户有权限的任意路径；
- 打开网络连接并外发数据；
- 启动自己的子进程。

`docs/agent.md` 和 `readagent.md` 已经如实写明“进程分离不等于完整的文件或网络沙箱”。

## 2. 目标与非目标

目标：

- 文件读取限定在系统运行库、Python/依赖目录、项目根目录、当前工作区和本次临时目录；
- 文件写入只允许工作区和本次临时目录；
- 默认禁止网络；
- 脚本退出或超时后终止整个进程树，不留下后台子进程；
- 隔离不可用时，`required` 模式必须在启动前明确失败，不能静默降级；
- 运行结果和界面能看出实际使用的隔离级别。

非目标：

- 防御内核漏洞、同用户提权、本地管理员或物理访问；
- 防御侧信道和资源耗尽（CPU/内存配额另行处理）；
- 保护主桌面进程本身（本设计只约束脚本子进程）；
- 取代现有审批模式；审批和隔离是两层独立防线。

## 3. 策略模式

新增配置项 `script_sandbox`（环境变量 `NOVADES_SCRIPT_SANDBOX` 可覆盖）：

| 模式 | 行为 |
|---|---|
| `off` | 保持当前行为；结果中标记 `sandbox.backend="none"`，界面给出明确提示 |
| `best-effort` | 有可用后端就包装；没有后端时按 `off` 运行并记录 warning |
| `required` | 没有可用后端就拒绝执行，返回结构化错误，不启动进程 |

每次执行的结果和建议新增字段：

```json
{
  "sandbox": {
    "mode": "best-effort",
    "backend": "bwrap",
    "file_isolation": true,
    "network": "denied",
    "warnings": []
  }
}
```

UI 用它显示“沙箱：bwrap / 仅进程隔离 / 关闭”，避免把 `off` 误认为已隔离。

## 4. 平台后端

### 4.1 Linux：bubblewrap

优先检测 `bwrap`。命令骨架：

```text
bwrap
  --die-with-parent --new-session
  --unshare-all
  --cap-drop ALL
  --ro-bind /usr /usr
  --ro-bind /lib /lib
  --ro-bind /lib64 /lib64
  --ro-bind <python-prefix> <python-prefix>
  --ro-bind <project-root> <project-root>
  --bind <workspace> <workspace>
  --bind <run-temp> <run-temp>
  --tmpfs /tmp
  --proc /proc
  --dev /dev
  --chdir <project-root>
  -- <python> -m cq_editor.agent.cad_worker <args...>
```

要点：

- 不传 `--share-net`，即无网络；
- 工作区和临时目录是唯一可写 bind；
- Python 前缀必须包含解释器、标准库和 site-packages；
- 如果 `bwrap` 不存在，`required` 模式拒绝执行；不自动退回 `unshare`，因为错误配置的 namespace 很容易静默失去隔离。

### 4.2 macOS：sandbox-exec

使用 `sandbox-exec -f <profile> <worker-command>`。profile 采用默认拒绝：

```scheme
(deny default)
(allow process-exec (subpath "<python-prefix>"))
(allow process-exec (subpath "<project-root>"))
(allow file-read* (subpath "<python-prefix>") (subpath "<project-root>"))
(allow file-read* file-write* (subpath "<workspace>") (subpath "<run-temp>"))
(allow file-read* (subpath "/System") (subpath "/usr/lib") (subpath "/Library"))
(allow file-write* (subpath "/private/tmp"))
(deny network*)
```

注意：`sandbox-exec` 已被 Apple 标记为 deprecated，但在当前 macOS 上仍可用；如果未来不可用，`required` 模式拒绝执行，`best-effort` 记录 warning 并回退。不要用 App Sandbox entitlement 伪装成 CLI 沙箱，它面向打包的 GUI 应用。

### 4.3 Windows：WSL 2 与 Job Object

WSL 2 后端使用发行版内的 `/usr/bin/bwrap` 和 Linux CAD Python。它创建独立的
文件挂载、进程和网络命名空间，清空继承环境，只映射指定的 Windows 工作区与
本次运行临时目录用于写入，NovaDes 源码与 Linux 运行时只读。配置见
[Agent 使用说明](agent.md#生成脚本的沙箱)。工作区须独立于安装目录，bubblewrap
须支持 `--disable-userns`。配置的 WSL 后端启动失败时保留错误，由调用方处理。

未配置 WSL 时，`best-effort` 使用 Job Object 收敛 Windows 进程树。
`required` 需要文件隔离，拒绝使用 Job Object。

#### 原生 AppContainer 备选设计

原生 Windows 文件隔离的备选方案是 AppContainer。Job Object 和 restricted token 负责进程或资源约束。

计划步骤：

1. 用 `CreateAppContainerProfile` / `DeriveAppContainerSidFromAppContainerName` 获取每个安装实例的 AppContainer SID（无需管理员）。
2. 通过 ACL 只给该 SID：
   - Python 解释器、标准库、site-packages、项目根目录：读取 + 执行；
   - 当前工作区、本次临时目录：读取 + 写入 + 删除；
   - 系统目录依赖 `ALL APPLICATION PACKAGES` 的默认授权。
3. 用 `STARTUPINFOEX` + `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES` 启动 worker，能力集不包含 `internetClient`，即默认无网络。
4. 同时创建 Job Object，设置 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`，确保父进程退出时子进程树一起结束。
5. 每次执行结束清理临时目录；AppContainer profile 和 ACL 的清理策略需要单独测试（profile 是用户级持久对象，不能每次执行都创建新的）。

必须验证的风险：

- OpenCASCADE/build123d 从 site-packages 加载 DLL 时是否被 ACL 阻断；
- venv、conda、PyInstaller 冻结版三种 Python 布局；
- 工作区位于网络共享、OneDrive 或非 NTFS 文件系统时的行为；
- ACL 递归设置的耗时（目标：首次 < 2 秒，后续缓存）；
- 杀毒/EDR 对 AppContainer 子进程的拦截；
- `write_and_run` 之外的工具（几何检查、netgen、ccx）是否也要使用同一包装。

如果 AppContainer 在目标环境不可行，`best-effort` 可以退回 restricted token + Job Object，但必须报告：

```json
{"backend": "job-object", "file_isolation": false, "network": "allowed"}
```

`required` 模式不接受这个降级。

## 5. 接入点（已实现）

`cq_editor/agent/sandbox.py` 只负责“决策和构造命令”，不直接启动进程：

```python
plan = sandbox.plan(
    command=worker_command(...),
    mode=config.script_sandbox,
    workspace=workdir,
    run_temp=temp_dir,
    project_root=root,
    env=env,
)
# plan.command / plan.cwd / plan.env / plan.kwargs / plan.info
```

`cad_process.py` 只消费 `plan`，在 outcome 中带上 `plan.info`，并在
`required` 无后端时于 `Popen` 之前返回 `SandboxUnavailable`。Windows 的
`plan.attach()` 在进程启动后把 worker 加入 Job Object；加入失败会终止进程并
返回 `SandboxFailed`，不会自动重试无沙箱版本。

需要评估是否同样接入：

- `geometry_check_process.py`；
- `fea/netgen_mesh.py` 和 `fea/calculix.py` 的外部求解器；
- `export` 子进程。

这些进程同样运行模型生成的内容，至少要在文档中列明哪些已接入、哪些没有。

## 6. 失败与回退

- `required` + 无后端：启动前返回 `sandbox_unavailable`，附带安装提示（例如安装 `bubblewrap`），不执行脚本。
- 后端启动失败：终止进程树，返回 `sandbox_failed`，不自动重试无沙箱版本。
- ACL 设置失败：不启动进程，错误中给出失败路径和所需权限。
- 运行中超时/取消：沿用现有取消标志，先协作取消，再终止进程树；AppContainer/Job Object 必须一起关闭。
- 清理失败：不影响结果返回，但记录 warning，避免下次执行复用脏目录。
- 所有回退都必须是显式的：结果字段、日志和 UI 三处一致。

## 7. 验证步骤

单元测试（不需要真实沙箱，已实现于 `tests/agent/test_sandbox.py`）：

- 模式选择：`off` / `best-effort` / `required`；
- `required` 无后端时抛结构化错误，且不调用 `Popen`；
- Linux/macOS 命令和 profile 构造器的快照测试；
- 环境变量仍不包含 provider 凭据；
- outcome 的 `sandbox` 字段完整。

真实沙箱负向测试（每个平台单独跑）：

- 读取工作区外的 `~/.ssh/id_rsa` 或用户目录文件：拒绝；
- 写入工作区外路径：拒绝；
- 连接本地 TCP 监听端口：拒绝（或明确报告 network=allowed）；
- 启动子进程并尝试在父进程退出后继续运行：被 Job Object/进程树清理；
- 读取工作区、写临时目录、导出 BREP：允许。

正向回归：

- `write_and_run` 跑一个最小 build123d 脚本；
- `run_current_script` 完整路径；
- 导入 OpenCASCADE、导出 BREP/STEP；
- 执行时间对比（无沙箱 vs 沙箱），记录启动开销。

Windows 真机矩阵：

- 全新用户、已有用户；
- Python 装在用户目录 / Program Files / venv / 冻结版；
- 工作区在本地 NTFS / 网络共享 / OneDrive；
- 杀毒软件开启和关闭；
- 无网络时执行和需要本地求解器时执行。

## 8. 分阶段落地

1. [已完成] 设计评审 + `sandbox.py` 决策层 + 构造器单测（默认 `off`，不改变行为）。
2. [已完成] Linux `bwrap`、macOS `sandbox-exec` 的 `best-effort` 接入。
3. [待做] Windows AppContainer spike：只跑最小脚本，验证 DLL 加载、ACL、网络和进程树。
4. [待做] Windows 接入后，在支持的平台把默认值切到 `required`；保留 `off` 便于排障。
5. [待做] 评估几何检查/FEA/导出子进程的接入顺序。

## 9. 风险与开放问题

- AppContainer 对 site-packages 的 ACL 递归设置可能很慢，需要缓存或安装时预置。
- 网络共享和云盘路径可能不在本地 ACL 的有效范围内。
- `sandbox-exec` 的未来可用性不确定。
- `bwrap` 在部分发行版默认未安装，或用户命名空间被禁用。
- 沙箱内 build123d/OpenCASCADE 的行为必须逐项验证，不能只测 `print()`。
- 子进程（ccx、netgen）是否允许写临时目录、读材料库，需要单独列白名单。
- 需要决定失败时是“拒绝执行”还是“提示用户手动关闭沙箱”；安全默认应是拒绝。
