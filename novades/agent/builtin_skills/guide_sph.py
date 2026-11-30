# -*- coding: utf-8 -*-
"""Built-in guide: SPH simulation through run_sph and frame review."""
from __future__ import annotations

from ..skill_files import Skill

SPH_SKILL = Skill(
    name="sph",
    title="SPH 仿真与结果审查",
    description=(
        "用户要求流体/溃坝/晃荡/冲击类仿真，或 run_sph 返回后阅读；"
        "规定算例来源、完成判据、能量门禁、帧审查和“未检查”的报告方式。"
    ),
    content="""\
# SPH 仿真与结果审查

读这个技能当：用户要求流体、溃坝、晃荡、冲击类仿真，或 `run_sph` 返回后。

## 能力边界

- `run_sph` 经 WSL 调用 src2 求解器，后端 `cpu`/`cpu-gpu`/`mpi`；单/双精度是不同二进制。
  `cpu-gpu` 无 CUDA 时按 CPU 回退运行；`mpi` 用 `mpirun -np procs --mpi-distributed`。
- 算例来源三选一：`case=dam` 生成 2D Koshizuka 溃坝（固定水箱）；
  `case=geometry` 把模型实体填充为 3D 粒子（BRep 原生分类，非 STL 往返）；
  `case_dir` 运行工作区内已有算例目录（含 config.ini）。
- geometry 模式：study 必须给 `spacing_m`（米），`part` 选流体实体（省略用全部）；
  模型毫米按 `unit_scale`（默认 1e-3）换算为米，质量 = rho·dx³。
- 外部 STL 导入：study 设 `stl`（工作区内 STL 路径）即用该网格替代模型实体作流体体积
  （OCP 缝合成封闭实体再 BRep 分类填充，无需模型快照）；STL 须水密，否则报错。STL 面是
  三角面，无法映射平面壁面预算，故 STL 源默认自由流体（`stl_walls_dropped` 标记被丢弃的壁面）。
- 材料库（Tait 流体）：`material` 选 water/seawater/oil/glycerin，可用 `rho`、
  `viscosity`、`sound_speed_m`（弱可压人工声速，默认 40）、`tait_gamma`（默认 7）覆盖。
- 固体强度模型：study 设 `solid` 选固体剖面（而非 `material`），把实体当固体动力学算。
  可用 `steel_4340`/`aluminum_6061`（Johnson-Cook 塑性 + Mie-Gruneisen EOS）、
  `elastic_steel`/`elastic_aluminum`（plastic_kinematic 纯弹性，sigma_y=1e30，无 EOS）。
  `solid_overrides` 可覆盖 `rho`/`cMat`/`eos`（cMat 长度须匹配：JC 16 项、PK 8 项）。
  预设是文献典型值（非认证）。固体是自由体，用 `node_sets` 锚定（如固定砧座），不用刚性壁面；
  `initial_velocity:[vx,vy,vz]` 给整体初速度（撞击）。JC 默认 damage_flag=0（不失效）。
  固体输出含 `VonMises`（应力）、`Epeff`（有效塑性应变）、`Damage` 等标量：弹性体 Epeff=0，
  JC 塑性体 Epeff>0，据此确认本构模型真正激活。HJC/Steinberg-Guinan/DP-damage 求解器支持但尚未接入。
- 壁面：`walls` 默认 `auto` 映射流体实体的平面（法向翻转入流体）；`walls="none"`
  关闭流体壁面。`container` 指定容器实体，其朝向流体的内表面成为壁面（法向不翻转），
  设容器时流体 auto 壁面自动抑制以免重复。
- 曲面壁面是**平面多边形近似**：求解器刚性壁面为平面且上限 8 个（MaxRigidWalls），
  圆柱面按剩余预算切成切平面 facets（`wall_facets` 设总预算，默认 8）。报告
  `faceted`（每面 facet 数）、`skipped_curved`（预算不足跳过）、`unsupported_surfaces`
  （球面/自由曲面不支持）、`wall_truncated`（平面壁面超预算被截断）。近似精度有限，
  需说明；精确曲面边界需修改求解器，不在当前能力内。
- 固定/约束粒子集：study `node_sets` 数组定义命名粒子集，每集 `{name, region:{min,max}
  或 ids:[UID], kind:spc/velocity/force, flag:[fx,fy,fz], value:[vx,vy,vz]}`（region 单位米，
  UID 从 1 起；flag 默认 1,1,1、value 默认 0,0,0 即完全固定于初始位置）。生成
  `%node_set`+`%boundary_<kind>` 卡，**仅 cpu/cpu-gpu 支持**；MPI streaming 输入拒绝
  prescribed boundaries/node sets（DataIn_Dispatch），配 `backend=mpi` 会自动丢弃这些卡
  （报告 `mpi_boundaries_dropped=true`，须说明）。报告 `node_set_count`、
  `constrained_particles`、`node_sets`。固定集在重力下位移为 0，可锚定底部/夹持区域。
- MPI 后端限制：求解器拒绝刚性壁面/周期/XSPH/MLS（density_reinit）/wall_extrap 等组合。
  `case=geometry` 配 `backend=mpi` 会**自动丢弃壁面与这些卡片**，生成自由流体 deck
  （报告 `mpi_walls_dropped=true` 表示壁面被丢弃，须说明）；含壁面的算例请用 cpu/cpu-gpu，
  或用 `case_dir` 提供兼容卡片。MPI 忽略 `--validate-only`（直接求解），输出为 `.pvtu`
  并行帧，能量日志 `s<seg>mpi_energy.csv` 不含势能项（重力驱动算例漂移会偏大）。
  MPI 续算与 `.pvtu` 视口显示**已接入**（见下）。
- 异步作业：长时间求解用 `start_sph_job`（参数同 run_sph），立即返回 `job_id`，
  后台线程求解不阻塞其他工具；`sph_job_status(job_id, wait=秒≤25)` 轮询/等待结果，
  `sph_job_cancel(job_id)` 终止求解进程。作业索引持久化于工作区 tmp/sph-jobs.json。
- 续算：`restart=true` 从最近检查点续算（或正整数指定步），`checkpoint_interval`
  设保存间隔（默认 500 步）。cpu/cpu-gpu 读 `.rst`；MPI 读分布式
  `mpi_checkpoint_<step>.manifest`（支持改 rank 数重分区）。MPI 有写保护：重复提交
  已存在的检查点会 MPI_ABORT，所以**MPI 须从最后一个检查点续算并延长 `end_time_s`**
  才能跑新步（同终止时间只会立即正常结束）。取消或超时的算例可用续算接着跑。
- 缺少二进制或 WSL 时返回 `available=false` / `not_available`，必须写
  “未检查”，并转述 install_hint（NOVADES_SPH / NOVADES_SPH_ROOT）。

## 完成判据与质量门禁

- 显式动力学没有残差收敛概念；完成 = 到达 `end_time_s`。工具按日志标志
  （Normal Termination! 且无错误模式）判定，退出码单独不可信——不要自行
  用退出码或“跑完了”下结论。
- cpu/cpu-gpu 求解前有 `--validate-only` 门禁；`validate_failed` 是输入错误，改 study
  或算例卡片，不要反复重试同一输入。MPI 无独立校验，不兼容卡片在启动时 MPI_ABORT，
  表现为 `solver_failed`（stdout_tail 含拒绝原因）。
- 能量漂移是质量门禁：读 `checks` 里 `energy_drift` 的实际值与限值；
  `status=fails` 或 `finding.severity=error` 必须报告失败。
- `warning` 不是通过；粒子数变化（侵蚀）要原样报告。
- 结果是首轮工程校核，不是认证；单精度与 VTK 文本精度有限，精确数值对比
  以能量历史为准。

## 结果审查

- 数值：报告 `frames.count`、`energy.drift_pct`、`progress`（最后步/时间）、
  `checks` 与 `findings` 的实际值。geometry 模式还要报告 `material`、
  `particle_count`、`wall_count`、`faceted`、`skipped_curved`、`wall_truncated`；
  曲面壁面是平面近似，须说明 facet 数与精度限制。固体（`solid` 非空）还要报告
  `solid_model`，并用帧标量 `VonMises`/`Epeff` 佐证本构激活（弹性 Epeff=0、JC 塑性 Epeff>0）；
  MPI 固体帧无 VonMises/Epeff（MPI 输出标量精简），只能报能量/压力/密度。
- 能量漂移按运行能量尺度（`energy.energy_scale`）归一，不是相对首行总能量；
  居中于重力原点的物体总能量可能近零但守恒良好，不要据此误判失败。
- 视觉：`show_sph_frame(case_dir=run_sph 返回的 case_dir, field=...)` 在
  视口显示按场着色的粒子点云，随后 `capture_viewport` 截图审查；默认隐藏
  虚拟壁面粒子，色标按 95 百分位截断（`percentile=100` 恢复全范围）。
  串行 `.vtk` 与 MPI `.pvtu`/`.vtu` 并行帧都支持（自动拼接各 rank 分片）；MPI 帧无
  壁面粒子，`fluid_only` 不过滤。`SpecificEnergy` 自动别名到 `energy` 场。
- 可用场：velocity（速度幅值）、pressure、density、von_mises、damage、
  energy、temperature 等；`frame` 默认最后一帧，负数从末尾数。
- 截图看到的不等于数值检查；两者都要做，缺哪项写“未检查”。

## 报告模板

交付时写清：算例来源与参数、后端/精度、是否到达终止时间、能量漂移实际值、
帧数、checks/findings 结论、哪些要求未检查及原因、仍存在的假设或风险。
""",
)

__all__ = ["SPH_SKILL"]