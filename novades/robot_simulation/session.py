"""One loaded URDF plus the joint, pose and scene state that belong to it."""

from dataclasses import dataclass, field
from pathlib import Path

from .urdf import Robot
from .viewport import RobotViewport


@dataclass
class RobotSession:
    path: Path
    robot: Robot
    scene: RobotViewport
    positions: dict
    frames: dict
    warnings: list
    poses: list = field(default_factory=list)
    mesh_root: Path | None = None

    def roots(self):
        """Where relative STL paths are looked up: URDF folder, then override."""
        base = self.path.parent
        return (base,) if self.mesh_root is None else (self.mesh_root, base)
