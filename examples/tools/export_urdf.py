"""台灯 URDF 生成器。

用与台灯建模脚本完全相同的参数重建零件，把每个零件转换到各自 link 的局部
坐标系、按米制导出 STL，计算质量/惯量并写出 lamp.urdf，最后做自检。

用法：作为 NovaDes 编辑器脚本运行，或在本目录下 `python tools/export_urdf.py`
（工作目录会决定 lamp.urdf / meshes 的输出位置）。
"""
import os
import math
import xml.etree.ElementTree as ET
from math import radians, cos, sin

from build123d import *

# ======================== 台灯参数（与建模脚本一致，单位 mm） ========================
BASE_D = 130.0
BASE_H = 16.0
STEM_D = 16.0
STEM_H = 250.0
ARM_D = 14.0
ARM_L = 230.0
ARM_ANGLE = 45.0
JOINT_R = 13.0
JOINT_W = 28.0
WRIST_R = 11.0
WRIST_W = 24.0
SHADE_TOP_R = 20.0
SHADE_BOT_R = 52.0
SHADE_H = 65.0
SHADE_WALL = 3.0
SHADE_TILT = 45.0
BULB_R = 11.0
CW_L = 45.0
BULB_Z = (SHADE_H - 18.0) - SHADE_H      # 灯泡中心相对灯罩腕部原点 = -18

MM = 0.001                                # mm -> m
MESH_TOL = 3e-4                           # STL 线性弦高容差（米）= 0.3 mm
MESH_ANG_TOL = 0.30                       # STL 角度容差（弧度）
# 三角面片是弦逼近，包围盒会比真实曲面略小，回读阈值取容差的 4 倍
BB_TOL = 4 * MESH_TOL


# ======================== 零件几何 ========================
def build_base(diameter, height, stem_d):
    foot = Cone(diameter / 2, diameter * 0.39, height).moved(Location((0, 0, height / 2)))
    boss = Cylinder(stem_d * 0.75, 10).moved(Location((0, 0, height + 5)))
    switch = Cylinder(7, 5).moved(Location((diameter * 0.27, 0, height + 2.5)))
    return foot + boss + switch


def build_stem(diameter, height, base_height):
    rod = Cylinder(diameter / 2, height).moved(Location((0, 0, base_height + height / 2)))
    collar = Cylinder(diameter * 0.8, 12).moved(Location((0, 0, base_height + 6)))
    return rod + collar


def build_joint(radius, width, center, vertical=False):
    """铰链关节圆柱。

    默认销轴沿 X（腕部俯仰）；vertical=True 时销轴竖直，绕 Z 轴在 XY 平面内摆动。
    """
    j = Cylinder(radius, width)
    if not vertical:
        j = j.moved(Location((0, 0, 0), (0, 1, 0), 90))
    return j.moved(Location(center))


def build_arm(diameter, length, angle_deg, start):
    return Cylinder(diameter / 2, length).moved(
        Location(start)
        * Location((0, 0, 0), (1, 0, 0), angle_deg - 90)
        * Location((0, 0, length / 2))
    )


def build_counterweight(elbow, length, rod_r=5.0, ball_r=9.0):
    rod = Cylinder(rod_r, length).moved(
        Location(elbow) * Location((0, 0, 0), (1, 0, 0), 90) * Location((0, 0, length / 2))
    )
    ball = Sphere(ball_r).moved(Location((elbow[0], elbow[1] - length, elbow[2])))
    return rod + ball


def shade_frame(tilt_deg, wrist, height):
    return Location(wrist) * Location((0, 0, 0), (1, 0, 0), tilt_deg) * Location((0, 0, -height))


def build_shade(top_r, bot_r, height, wall, frame):
    outer = Cone(bot_r, top_r, height).moved(Location((0, 0, height / 2)))
    inner_h = height - 8 + 3
    inner = Cone(bot_r - wall, top_r - wall, inner_h).moved(Location((0, 0, inner_h / 2 - 3)))
    return (outer - inner).moved(frame)


def build_bulb(radius, frame, z_local):
    return Sphere(radius).moved(frame * Location((0, 0, z_local)))


# ======================== 装配定位（世界坐标） ========================
elbow = (0.0, 0.0, BASE_H + STEM_H)
wrist = (
    elbow[0],
    elbow[1] + ARM_L * cos(radians(ARM_ANGLE)),
    elbow[2] + ARM_L * sin(radians(ARM_ANGLE)),
)
shade_fr = shade_frame(SHADE_TILT, wrist, SHADE_H)

base_w = build_base(BASE_D, BASE_H, STEM_D)
stem_w = build_stem(STEM_D, STEM_H, BASE_H)
arm_w = build_arm(ARM_D, ARM_L, ARM_ANGLE, elbow)
elbow_joint_w = build_joint(JOINT_R, JOINT_W, elbow, vertical=True)
wrist_joint_w = build_joint(WRIST_R, WRIST_W, wrist)
cw_w = build_counterweight(elbow, CW_L)
shade_w = build_shade(SHADE_TOP_R, SHADE_BOT_R, SHADE_H, SHADE_WALL, shade_fr)
bulb_w = build_bulb(BULB_R, shade_fr, SHADE_H - 18)

# 关节轴（肘、腕铰链）跟随摆臂
arm_link_w = arm_w + elbow_joint_w + wrist_joint_w + cw_w
shade_link_w = shade_w

# ======================== link 局部坐标系（世界 -> 局部 的逆变换） ========================
inv_base = Location((0, 0, 0))
inv_stem = Location((0, 0, -BASE_H))
# 肘关节绕竖直 Z 轴旋转（XY 平面内摆动），所以 arm_link 的局部坐标系与基座同向，
# 只把原点平移到肘部，不再带 ARM_ANGLE 的旋转。
inv_arm = Location((-elbow[0], -elbow[1], -elbow[2]))
inv_shade = Location((0, 0, 0), (1, 0, 0), -SHADE_TILT) * Location(
    (-wrist[0], -wrist[1], -wrist[2])
)


# ======================== 惯量 / 质量 ========================
def volume_props(shape):
    """返回 (volume_mm3, com_mm, I_mm5) ，惯量张量关于质心。"""
    try:
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps

        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape.wrapped, props)
        vol = props.Mass()
        c = props.CentreOfMass()
        m = props.MatrixOfInertia()
        I = [[m.Value(i + 1, j + 1) for j in range(3)] for i in range(3)]
        return vol, (c.X(), c.Y(), c.Z()), I, "OCP.GProp"
    except Exception as exc:
        bb = shape.bounding_box()
        sx, sy, sz = bb.size.X, bb.size.Y, bb.size.Z
        vol = sx * sy * sz
        ctr = bb.center()
        I = [
            [vol * (sy ** 2 + sz ** 2) / 12.0, 0.0, 0.0],
            [0.0, vol * (sx ** 2 + sz ** 2) / 12.0, 0.0],
            [0.0, 0.0, vol * (sx ** 2 + sy ** 2) / 12.0],
        ]
        return vol, (ctr.X, ctr.Y, ctr.Z), I, f"bbox_fallback({exc})"


SCALE_ERRORS = []


def to_meters(shape):
    """把 mm 几何缩放到米。返回 (shape, 方法名, 是否成功)。

    注意：不能用 Shape.scale()，它只缩放几何、不缩放 Location 的平移量，
    会让带平移的 link 局部网格整体偏移。gp_Trsf 按原点缩放才是正确的。
    """
    try:
        from OCP.gp import gp_Trsf
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from build123d.topology import Shape as B3dShape

        trsf = gp_Trsf()
        trsf.SetScaleFactor(MM)
        api = BRepBuilderAPI_Transform(shape.wrapped, trsf, True)
        return B3dShape.cast(api.Shape()), "gp_Trsf.SetScaleFactor", True
    except Exception as exc:
        SCALE_ERRORS.append(f"gp_Trsf: {exc!r}")
    try:
        return shape.scale(MM), "shape.scale", True
    except Exception as exc:
        SCALE_ERRORS.append(f"shape.scale: {exc!r}")
        return shape, f"未缩放（URDF 用 scale 属性补偿）: {exc}", False


BASE = os.getcwd()
MESH_DIR = os.path.join(BASE, "meshes")
os.makedirs(MESH_DIR, exist_ok=True)
os.makedirs(os.path.join(BASE, "tmp"), exist_ok=True)

LINKS = [
    dict(name="base_link", world=base_w, inv=inv_base, rho=7200.0,
         color=(0.18, 0.18, 0.20), mat="base_cast_iron"),
    dict(name="stem_link", world=stem_w, inv=inv_stem, rho=2700.0,
         color=(0.55, 0.56, 0.58), mat="brushed_aluminum"),
    dict(name="arm_link", world=arm_link_w, inv=inv_arm, rho=2700.0,
         color=(0.55, 0.56, 0.58), mat="brushed_aluminum"),
    dict(name="shade_link", world=shade_link_w, inv=inv_shade, rho=2700.0,
         color=(0.90, 0.88, 0.82), mat="shade_enamel"),
    dict(name="bulb_link", world=bulb_w, inv=inv_shade * Location((0, 0, -BULB_Z)),
         rho=2500.0, color=(1.00, 0.95, 0.70), mat="bulb_glass"),
]

# 灯泡 link 的局部网格就是一个位于原点的球
bulb_local = Sphere(BULB_R)

link_data = {}
report = []
scale_ok = True
scale_methods = set()

for spec in LINKS:
    name = spec["name"]
    local = bulb_local if name == "bulb_link" else spec["world"].moved(spec["inv"])
    vol_mm3, com_mm, I_mm5, method = volume_props(local)
    rho = spec["rho"]
    mass = vol_mm3 * rho * 1e-9
    com_m = tuple(v * MM for v in com_mm)
    I_kgm2 = [[v * rho * 1e-15 for v in row] for row in I_mm5]

    mesh_shape, how, ok = to_meters(local)
    scale_methods.add(how)
    scale_ok = scale_ok and ok
    mesh_path = os.path.join(MESH_DIR, f"{name}.stl")
    export_stl(mesh_shape, mesh_path, tolerance=MESH_TOL,
               angular_tolerance=MESH_ANG_TOL)

    bb_local = local.bounding_box()
    bb_min_t = (bb_local.min.X, bb_local.min.Y, bb_local.min.Z)
    bb_max_t = (bb_local.max.X, bb_local.max.Y, bb_local.max.Z)
    link_data[name] = dict(
        mass=mass, com=com_m, inertia=I_kgm2, mesh=f"meshes/{name}.stl",
        mesh_shape=mesh_shape,
        color=spec["color"], mat=spec["mat"], vol=vol_mm3, method=method,
        bb_local=(bb_min_t, bb_max_t),
        world=spec["world"], inv=spec["inv"],
    )
    report.append(
        f"[link] {name:<11} vol={vol_mm3:11.2f}mm3 mass={mass:8.5f}kg "
        f"props={method} mesh={os.path.getsize(mesh_path)}B"
    )
    report.append(
        "        com(mm)=({:.4f}, {:.4f}, {:.4f})  I(kg·m²)= Ixx={:.6e} Iyy={:.6e} "
        "Izz={:.6e} Ixy={:.3e} Ixz={:.3e} Iyz={:.3e}".format(
            com_mm[0], com_mm[1], com_mm[2],
            I_kgm2[0][0], I_kgm2[1][1], I_kgm2[2][2],
            I_kgm2[0][1], I_kgm2[0][2], I_kgm2[1][2],
        )
    )

# ======================== 关节 ========================
JOINTS = [
    dict(name="base_to_stem", type="fixed", parent="base_link", child="stem_link",
         xyz=(0.0, 0.0, BASE_H), rpy=(0.0, 0.0, 0.0)),
    dict(name="elbow", type="revolute", parent="stem_link", child="arm_link",
         xyz=(0.0, 0.0, STEM_H), rpy=(0.0, 0.0, 0.0),
         axis=(0.0, 0.0, 1.0), limit=(-radians(90), radians(90))),
    # arm_link 局部系与基座同向（Z 朝上），腕部偏移就在 YZ 平面内按 45° 摆臂分解
    dict(name="wrist", type="revolute", parent="arm_link", child="shade_link",
         xyz=(0.0, ARM_L * cos(radians(ARM_ANGLE)), ARM_L * sin(radians(ARM_ANGLE))),
         rpy=(radians(SHADE_TILT), 0.0, 0.0),
         axis=(1.0, 0.0, 0.0), limit=(-radians(50), radians(50))),
    dict(name="shade_to_bulb", type="fixed", parent="shade_link", child="bulb_link",
         xyz=(0.0, 0.0, BULB_Z), rpy=(0.0, 0.0, 0.0)),
]


def f(x, nd=6):
    v = round(x, nd)
    if abs(v) < 10 ** (-nd):
        v = 0.0
    return f"{v:.{nd}f}"


def vec(v, nd=12):
    return " ".join(f(c, nd) for c in v)


# ======================== 写 URDF ========================
xml_parts = ['<?xml version="1.0" encoding="utf-8"?>']
xml_parts.append('<!-- 悬臂式建筑师台灯 URDF；单位：米。由 NovaDes 台灯模型导出 -->')
xml_parts.append('<robot name="architect_lamp">')

used_mats = {}
for name, d in link_data.items():
    used_mats.setdefault(d["mat"], d["color"])
for mat, col in used_mats.items():
    rgba = " ".join(f(c, 3) for c in col) + " 1"
    xml_parts.append(f'  <material name="{mat}">')
    xml_parts.append(f'    <color rgba="{rgba}"/>')
    xml_parts.append("  </material>")

for name, d in link_data.items():
    I = d["inertia"]
    mesh_scale = "" if scale_ok else ' scale="0.001 0.001 0.001"'
    xml_parts.append(f'  <link name="{name}">')
    xml_parts.append("    <inertial>")
    xml_parts.append(f'      <origin xyz="{vec(d["com"])}" rpy="0 0 0"/>')
    xml_parts.append(f'      <mass value="{f(d["mass"], 6)}"/>')
    xml_parts.append(
        f'      <inertia ixx="{f(I[0][0], 9)}" ixy="{f(I[0][1], 9)}" '
        f'ixz="{f(I[0][2], 9)}" iyy="{f(I[1][1], 9)}" iyz="{f(I[1][2], 9)}" '
        f'izz="{f(I[2][2], 9)}"/>'
    )
    xml_parts.append("    </inertial>")
    for tag in ("visual", "collision"):
        xml_parts.append(f"    <{tag}>")
        xml_parts.append('      <origin xyz="0 0 0" rpy="0 0 0"/>')
        xml_parts.append("      <geometry>")
        xml_parts.append(f'        <mesh filename="{d["mesh"]}"{mesh_scale}/>')
        xml_parts.append("      </geometry>")
        if tag == "visual":
            xml_parts.append(f'      <material name="{d["mat"]}"/>')
        xml_parts.append(f"    </{tag}>")
    xml_parts.append("  </link>")

for j in JOINTS:
    xml_parts.append(
        f'  <joint name="{j["name"]}" type="{j["type"]}">'
    )
    xml_parts.append(f'    <parent link="{j["parent"]}"/>')
    xml_parts.append(f'    <child link="{j["child"]}"/>')
    # URDF 长度单位是米，关节原点必须 mm -> m
    xml_parts.append(
        f'    <origin xyz="{vec([c * MM for c in j["xyz"]])}" rpy="{vec(j["rpy"])}"/>'
    )
    if j["type"] == "revolute":
        xml_parts.append(f'    <axis xyz="{vec(j["axis"], 3)}"/>')
        lo, hi = j["limit"]
        xml_parts.append(
            f'    <limit lower="{f(lo, 6)}" upper="{f(hi, 6)}" effort="10" velocity="1"/>'
        )
        xml_parts.append('    <dynamics damping="0.05" friction="0.10"/>')
    xml_parts.append("  </joint>")

xml_parts.append("</robot>")
urdf_text = "\n".join(xml_parts) + "\n"
urdf_path = os.path.join(BASE, "lamp.urdf")
with open(urdf_path, "w", encoding="utf-8") as fh:
    fh.write(urdf_text)

# ======================== 自检 ========================
report.append("")
report.append(f"工作目录: {BASE}")
report.append(f"缩放方法: {sorted(scale_methods)}  全部成功={scale_ok}")
report.append(f"缩放异常: {SCALE_ERRORS}")

root = ET.parse(urdf_path).getroot()
ok_mesh = True
seen_mesh = set()
for mesh in root.iter("mesh"):
    fname = mesh.get("filename")
    if fname in seen_mesh:
        continue
    seen_mesh.add(fname)
    p = os.path.join(BASE, fname)
    exists = os.path.isfile(p) and os.path.getsize(p) > 0
    ok_mesh = ok_mesh and exists
    size = os.path.getsize(p) if os.path.exists(p) else 0
    # 回读 STL，核对网格包围盒与导出前的米制几何一致
    stl_dev = float("nan")
    try:
        stl_bb = import_stl(p).bounding_box()
        src_bb = link_data[fname.split("/")[-1][:-4]]["mesh_shape"].bounding_box()
        stl_dev = max(
            abs(stl_bb.min.X - src_bb.min.X), abs(stl_bb.min.Y - src_bb.min.Y),
            abs(stl_bb.min.Z - src_bb.min.Z), abs(stl_bb.max.X - src_bb.max.X),
            abs(stl_bb.max.Y - src_bb.max.Y), abs(stl_bb.max.Z - src_bb.max.Z),
        )
    except Exception as exc:
        report.append(f"[mesh] {fname} 回读失败: {exc}")
    # STL 是三角面片弦逼近，包围盒会比真实曲面略小，阈值取弦高容差的 4 倍
    report.append(f"[mesh] {fname:<26} 存在={exists} 字节={size} "
                  f"回读包围盒偏差={stl_dev:.2e}m {'OK' if stl_dev < BB_TOL else 'CHECK'}")

links_xml = [l.get("name") for l in root.findall("link")]
joints_xml = root.findall("joint")
children = {j.find("child").get("link") for j in joints_xml}
parents = {j.find("parent").get("link") for j in joints_xml}
roots = [l for l in links_xml if l not in children]
report.append(f"[urdf] links={len(links_xml)} joints={len(joints_xml)} 根节点={roots} "
              f"孤立link={[l for l in links_xml if l not in parents and l not in children and len(links_xml) > 1]}")
report.append(f"[urdf] XML 解析成功，总质量={sum(d['mass'] for d in link_data.values()):.5f} kg")

# 惯量三角不等式（可物理实现性）
for name, d in link_data.items():
    I = d["inertia"]
    ixx, iyy, izz = I[0][0], I[1][1], I[2][2]
    tri = (ixx + iyy >= izz * (1 - 1e-9) and
           iyy + izz >= ixx * (1 - 1e-9) and
           ixx + izz >= iyy * (1 - 1e-9))
    report.append(f"[inertia] {name:<11} 三角不等式={'OK' if tri else 'FAIL'}")


# ======================== 运动学前向校验 ========================
def mat_mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def rx(a):
    c, s = cos(a), sin(a)
    return [[1, 0, 0], [0, c, -s], [0, s, c]]


def ry(a):
    c, s = cos(a), sin(a)
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def rz(a):
    c, s = cos(a), sin(a)
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def rpy_mat(r, p, y):
    return mat_mul(mat_mul(rz(y), ry(p)), rx(r))


IDENT = [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
frames = {"base_link": (IDENT, [0.0, 0.0, 0.0])}

# 关键：从已写出的 URDF 文件读取 joint origin（米），而不是内存中的 mm 参数，
# 否则 mm/m 单位写错时 FK 依然会算"对"。
xml_joints = []
for jx in root.findall("joint"):
    o = jx.find("origin")
    xyz_xml = [float(v) for v in o.get("xyz").split()] if o is not None else [0, 0, 0]
    rpy_xml = [float(v) for v in o.get("rpy").split()] if o is not None else [0, 0, 0]
    axis_xml = None
    ax = jx.find("axis")
    if ax is not None and ax.get("xyz"):
        axis_xml = [float(v) for v in ax.get("xyz").split()]
    xml_joints.append(dict(name=jx.get("name"), type=jx.get("type"),
                           parent=jx.find("parent").get("link"),
                           child=jx.find("child").get("link"),
                           xyz=xyz_xml, rpy=rpy_xml, axis=axis_xml))

for j in xml_joints:
    Rp, tp = frames[j["parent"]]
    Rj = rpy_mat(*j["rpy"])
    R = mat_mul(Rp, Rj)
    t = [tp[i] + sum(Rp[i][k] * j["xyz"][k] for k in range(3)) for i in range(3)]
    frames[j["child"]] = (R, t)

expect = {
    "stem_link": (0.0, 0.0, BASE_H * MM),
    "arm_link": (0.0, 0.0, elbow[2] * MM),
    "shade_link": (wrist[0] * MM, wrist[1] * MM, wrist[2] * MM),
}
bulb_c = shade_fr * Location((0, 0, SHADE_H - 18))
expect["bulb_link"] = (bulb_c.position.X * MM, bulb_c.position.Y * MM, bulb_c.position.Z * MM)
for name, e in expect.items():
    t = frames[name][1]
    dev = max(abs(t[i] - e[i]) for i in range(3))
    report.append(f"[fk] {name:<11} 世界原点=({t[0]:.6f}, {t[1]:.6f}, {t[2]:.6f}) "
                  f"期望=({e[0]:.6f}, {e[1]:.6f}, {e[2]:.6f}) 偏差={dev:.2e}m "
                  f"{'OK' if dev < 1e-6 else 'FAIL'}")


# 局部网格（米）+ link 坐标系 -> 世界包围盒是否与建模时的世界包围盒一致
def transform_bbox(shape, R, t):
    """用 3x3 旋转 R 与平移 t(米) 变换 shape，返回世界包围盒 (min, max)。"""
    from OCP.gp import gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from build123d.topology import Shape as B3dShape

    trsf = gp_Trsf()
    trsf.SetValues(
        R[0][0], R[0][1], R[0][2], t[0],
        R[1][0], R[1][1], R[1][2], t[1],
        R[2][0], R[2][1], R[2][2], t[2],
    )
    moved = BRepBuilderAPI_Transform(shape.wrapped, trsf, True).Shape()
    bb = B3dShape.cast(moved).bounding_box()
    return ((bb.min.X, bb.min.Y, bb.min.Z), (bb.max.X, bb.max.Y, bb.max.Z))


for name, d in link_data.items():
    R, t = frames[name]
    try:
        lo, hi = transform_bbox(d["mesh_shape"], R, t)
        checked = True
    except Exception as exc:
        report.append(f"[mesh-frame] {name:<11} 变换检查不可用: {exc}")
        checked = False
        continue
    bbw = d["world"].bounding_box()
    bbw_min = (bbw.min.X * MM, bbw.min.Y * MM, bbw.min.Z * MM)
    bbw_max = (bbw.max.X * MM, bbw.max.Y * MM, bbw.max.Z * MM)
    dev = max(
        max(abs(lo[i] - bbw_min[i]) for i in range(3)),
        max(abs(hi[i] - bbw_max[i]) for i in range(3)),
    )
    report.append(f"[mesh-frame] {name:<11} 局部网格按 URDF 位姿变换后的世界包围盒偏差={dev:.3e}m "
                  f"{'OK' if dev < 1e-6 else 'FAIL'}")


# ======================== 关节角前向校验（elbow 应在 XY 平面内摆动） ========================
def axis_rot(axis, q):
    """Rodrigues 公式：绕单位轴 axis 旋转 q 弧度。"""
    n = math.sqrt(sum(c * c for c in axis)) or 1.0
    x, y, z = [c / n for c in axis]
    c_, s_ = cos(q), sin(q)
    C = 1.0 - c_
    return [
        [c_ + x * x * C, x * y * C - z * s_, x * z * C + y * s_],
        [y * x * C + z * s_, c_ + y * y * C, y * z * C - x * s_],
        [z * x * C - y * s_, z * y * C + x * s_, c_ + z * z * C],
    ]


def fk_with_angles(joints, angles):
    """按 URDF 链递推各 link 世界位姿；revolute 关节按 axis + 角度旋转。"""
    out = {"base_link": (IDENT, [0.0, 0.0, 0.0])}
    pending = list(joints)
    while pending:
        progressed = False
        for j in list(pending):
            if j["parent"] not in out:
                continue
            Rp, tp = out[j["parent"]]
            Rj = rpy_mat(*j["rpy"])
            q = angles.get(j["name"], 0.0)
            if j["type"] == "revolute" and j["axis"]:
                Rj = mat_mul(Rj, axis_rot(j["axis"], q))
            R = mat_mul(Rp, Rj)
            t = [tp[i] + sum(Rp[i][k] * j["xyz"][k] for k in range(3))
                 for i in range(3)]
            out[j["child"]] = (R, t)
            pending.remove(j)
            progressed = True
        if not progressed:
            break
    return out


elbow_xml = [j for j in xml_joints if j["name"] == "elbow"][0]
axis_v = elbow_xml["axis"] or [0.0, 0.0, 0.0]
is_vertical = (abs(abs(axis_v[2]) - 1.0) < 1e-9
               and abs(axis_v[0]) < 1e-9 and abs(axis_v[1]) < 1e-9)
report.append(f"[axis] elbow 旋转轴=({vec(axis_v, 3)}) 竖直Z轴={is_vertical}")

r_expect = ARM_L * cos(radians(ARM_ANGLE)) * MM
z_expect = wrist[2] * MM
dz_max = 0.0
dr_max = 0.0
xy_samples = []
for deg in (-90.0, -60.0, -30.0, 30.0, 60.0, 90.0):
    fr = fk_with_angles(xml_joints, {"elbow": radians(deg)})
    t = fr["shade_link"][1]
    dz_max = max(dz_max, abs(t[2] - z_expect))
    dr_max = max(dr_max, abs(math.hypot(t[0], t[1]) - r_expect))
    xy_samples.append(f"{deg:+.0f}deg->({t[0]*1000:+.1f},{t[1]*1000:+.1f})mm")
report.append(f"[elbow] 摆动时腕部高度变化={dz_max:.2e}m 水平半径偏差={dr_max:.2e}m "
              f"{'OK' if (is_vertical and dz_max < 1e-9 and dr_max < 1e-6) else 'FAIL'}")
report.append(f"[elbow] 腕部水平位置采样: {', '.join(xy_samples)}")

report.append("")
report.append("关节表：")
for j in JOINTS:
    report.append(f"  {j['name']:<13} {j['type']:<8} {j['parent']} -> {j['child']} "
                  f"xyz(m)=({vec([c * MM for c in j['xyz']])}) rpy(rad)=({vec(j['rpy'])})")

report_path = os.path.join(BASE, "tmp", "urdf_report.txt")
with open(report_path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(report) + "\n")

print("\n".join(report))

# 预览：显示整灯装配（独立运行 python tools/export_urdf.py 时无 show_object）
try:
    show_object(Compound(children=[
        base_w, stem_w, arm_link_w, shade_link_w, bulb_w
    ]))
except NameError:
    pass