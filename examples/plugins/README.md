# 示例插件源

这是一个本地插件源目录，可在「插件技能 → 插件源 → 添加插件源」中指向本目录。

## 用向导导入 CalculiX 或 NovaSim（src2）

「插件技能 → 导入本地求解器」会替你生成清单：选求解器类型，填可执行文件
（NovaSim 选 `sph`，CalculiX 选 `ccx` 或启动器），点「验证」当场确认能找到，
再点「导入并启用」。清单写在 `~/.novades/solvers/<种类>/plugin.json`，该目录
登记为名为「本地求解器」的插件源。

只有这两种求解器可以用向导导入：NovaDes 写入的输入文件和读取的结果文件是针对它们
写死的，插件只记录求解器在哪里、如何启动。

## 手写清单

`calculix/plugin.json` 演示声明式 WSL 求解器配置：

- `kind`：`fea_solver` 供 FEA 使用，`sph_solver` 供 SPH 使用；`api_version: 1` 对应当前插件接口。
- `runtime: wsl` 让 NovaDes 在 WSL 中查找并执行求解器。
- `executable`（CalculiX）：WSL 发行版内的命令名，如 `ccx`，或 Linux 绝对路径。
- `solver_root`（src2）：src2 根目录，NovaDes 按其下的 `release/<后端>/<精度>/sph` 查找。
  src2 只有 Linux 可执行文件，只能用 WSL。
- `env_var` 可覆盖可执行文件：`NOVADES_CCX`、`NOVADES_SPH`。
- `wsl_distro`（可选）：求解器所在的 WSL 发行版。省略时用 `NOVADES_CCX_WSL_DISTRO` /
  `NOVADES_SPH_WSL_DISTRO` 指定的发行版，都没设则用 WSL 默认发行版。

在所选发行版安装 Linux 版 CalculiX 后启用插件。Ubuntu 可用 `sudo apt install calculix-ccx`。
启用的求解器在工作区目录中读写同一份输入和结果。

同族插件（多个 CalculiX，或多个 src2）同时启用时，只有排在目录前面的那个生效。

只应添加可信的本地插件源：`executable` 指向的程序会以当前用户权限运行。
