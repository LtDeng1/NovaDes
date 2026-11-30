"""Load a URDF kinematic tree and express its poses in CAD millimeters."""

from dataclasses import dataclass
from math import hypot, isfinite
from pathlib import Path
from xml.etree import ElementTree as ET

from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

MM_PER_M = 1000
XACRO = "{http://www.ros.org/wiki/xacro}"


@dataclass
class Visual:
    kind: str
    dimensions: tuple[float, ...]
    frame: gp_Trsf
    filename: str = ""


@dataclass
class Joint:
    name: str
    kind: str
    parent: str
    child: str
    frame: gp_Trsf
    axis: tuple[float, ...]
    limits: tuple[float, float] | None
    mimic: tuple[str, float, float] | None

    @property
    def initial(self):
        return clamp(0.0, self.limits)


@dataclass
class Robot:
    name: str
    root: str
    links: dict[str, list[Visual]]
    joints: dict[str, Joint]
    ordered: list[Joint]
    warnings: list[str]


def clamp(value, limits):
    return value if limits is None else max(limits[0], min(limits[1], value))


def _attr(node, key, default=""):
    return default if node is None else node.get(key, default).strip()


def _number(raw, label):
    try:
        value = float(raw)
    except ValueError:
        value = float("nan")
    if not isfinite(value):
        raise ValueError(f"{label} 必须是有限数值。")
    return value


def _vector(node, key, default=""):
    values = tuple(_number(token, key) for token in _attr(node, key, default).split())
    if len(values) != 3:
        raise ValueError(f"{key} 需要三个数值。")
    return values


def _rotation(axis, angle):
    result = gp_Trsf()
    result.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(*axis)), angle)
    return result


def _origin(node):
    origin = node.find("origin")
    x, y, z = _vector(origin, "xyz", "0 0 0")
    roll, pitch, yaw = _vector(origin, "rpy", "0 0 0")
    result = _rotation((0, 0, 1), yaw)
    result.Multiply(_rotation((0, 1, 0), pitch))
    result.Multiply(_rotation((1, 0, 0), roll))
    result.SetTranslationPart(gp_Vec(x * MM_PER_M, y * MM_PER_M, z * MM_PER_M))
    return result


def _visual(node):
    geometry = node.find("geometry")
    if geometry is None or not len(geometry):
        return None
    shape = geometry[0]
    filename = ""
    if shape.tag == "box":
        sizes = _vector(shape, "size")
    elif shape.tag == "sphere":
        sizes = (_number(_attr(shape, "radius"), "radius"),)
    elif shape.tag == "cylinder":
        sizes = tuple(_number(_attr(shape, name), name) for name in ("radius", "length"))
    elif shape.tag == "mesh":
        filename = _attr(shape, "filename")
        sizes = _vector(shape, "scale", "1 1 1")
        if not filename or 0 in sizes:
            raise ValueError("网格需要文件名及非零比例。")
    else:
        return None
    if not filename and any(value <= 0 for value in sizes):
        raise ValueError("几何尺寸必须为正数。")
    return Visual(shape.tag, sizes, _origin(node), filename)


def _joint(node, name):
    kind = _attr(node, "type")
    if kind not in ("fixed", "revolute", "continuous", "prismatic"):
        raise ValueError(f"关节 {name} 的类型 {kind or '未指定'} 暂不支持。")
    axis = _vector(node.find("axis"), "xyz", "1 0 0")
    length = hypot(*axis)
    if not isfinite(length) or length == 0:
        raise ValueError(f"关节 {name} 的轴无效。")
    limits = None
    if kind in ("revolute", "prismatic"):
        limit = node.find("limit")
        lower, upper = (_number(_attr(limit, key), f"{name} {key}") for key in ("lower", "upper"))
        if lower > upper:
            raise ValueError(f"关节 {name} 的上下限顺序错误。")
        limits = lower, upper
    mimic = node.find("mimic")
    return Joint(
        name, kind, _attr(node.find("parent"), "link"), _attr(node.find("child"), "link"),
        _origin(node), tuple(value / length for value in axis), limits,
        None if mimic is None else (
            _attr(mimic, "joint"),
            _number(_attr(mimic, "multiplier", "1"), f"{name} multiplier"),
            _number(_attr(mimic, "offset", "0"), f"{name} offset"),
        ),
    )


def _mimic_order(joints):
    """Drivers precede their dependent joints, independently of tree order."""
    resolved = {}
    for joint in joints.values():
        chain = {}
        while joint.name not in resolved:
            if joint.name in chain:
                raise ValueError(f"关节 {joint.name} 的 mimic 引用形成循环。")
            chain[joint.name] = joint
            if joint.mimic is None:
                break
            driver = joints.get(joint.mimic[0])
            if driver is None or "fixed" in (joint.kind, driver.kind) or (
                (joint.kind == "prismatic") != (driver.kind == "prismatic")
            ):
                raise ValueError(f"关节 {joint.name} 的 mimic 驱动关节无效或类型不兼容。")
            joint = driver
        for joint in reversed(tuple(chain.values())):
            resolved[joint.name] = joint
    return resolved.values()


def parse_urdf(source: str) -> Robot:
    if "<!DOCTYPE" in source.upper() or "<!ENTITY" in source.upper():
        raise ValueError("URDF 中不能使用 DTD 或 XML 实体声明。")
    try:
        robot = ET.fromstring(source)
    except ET.ParseError as exc:
        raise ValueError(f"URDF XML 格式有误。{exc}") from exc
    name = _attr(robot, "name")
    if robot.tag != "robot" or not name:
        raise ValueError("URDF 根元素必须是带名称的 robot。")
    if any(node.tag.startswith(XACRO) for node in robot.iter()):
        raise ValueError("请先展开 Xacro，再导入生成的 URDF。")
    links = {}
    warnings = []
    for node in robot.findall("link"):
        link = _attr(node, "name")
        if not link or link in links:
            raise ValueError("连杆名称为空或重复。")
        links[link] = []
        for element in node.findall("visual"):
            visual = _visual(element)
            if visual is None:
                warnings.append(f"连杆 {link} 包含无法显示的几何。")
            else:
                links[link].append(visual)
    joints = {}
    incoming = set()
    outgoing = {link: [] for link in links}
    for node in robot.findall("joint"):
        joint_name = _attr(node, "name")
        if not joint_name or joint_name in joints:
            raise ValueError("关节名称为空或重复。")
        joint = _joint(node, joint_name)
        if joint.parent not in links or joint.child not in links or joint.parent == joint.child:
            raise ValueError(f"关节 {joint_name} 的父子连杆引用无效。")
        if joint.child in incoming:
            raise ValueError(f"连杆 {joint.child} 有多个父关节。")
        incoming.add(joint.child)
        outgoing[joint.parent].append(joint)
        joints[joint_name] = joint
    roots = links.keys() - incoming
    if len(roots) != 1:
        raise ValueError("URDF 必须有且仅有一个根连杆。")
    root = next(iter(roots))
    ordered = []
    queue = [root]
    for link in queue:
        for joint in outgoing[link]:
            ordered.append(joint)
            queue.append(joint.child)
    if len(queue) != len(links):
        raise ValueError("关节树存在环或未连接的连杆。")
    joints = {joint.name: joint for joint in _mimic_order(joints)}
    return Robot(name, root, links, joints, ordered, warnings)


def load_urdf(path: Path) -> Robot:
    return parse_urdf(path.read_text(encoding="utf-8-sig"))


def pose(robot: Robot, positions):
    frames = {robot.root: gp_Trsf()}
    values = {}
    violations = []
    for joint in robot.joints.values():
        if joint.mimic is None:
            value = positions.get(joint.name, joint.initial)
        else:
            driver, factor, offset = joint.mimic
            value = values[driver] * factor + offset
        if not isfinite(value):
            raise ValueError(f"关节 {joint.name} 的位置不是有限数值。")
        values[joint.name] = value
        if joint.limits and abs(clamp(value, joint.limits) - value) > 1e-9:
            violations.append(joint.name)
    for joint in robot.ordered:
        value = values[joint.name]
        if joint.kind == "prismatic":
            motion = gp_Trsf()
            motion.SetTranslation(gp_Vec(*(axis * value * MM_PER_M for axis in joint.axis)))
        elif joint.kind in ("revolute", "continuous"):
            motion = _rotation(joint.axis, value)
        else:
            motion = gp_Trsf()
        frames[joint.child] = frames[joint.parent].Multiplied(joint.frame).Multiplied(motion)
    return frames, values, violations
