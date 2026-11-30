# -*- coding: utf-8 -*-
"""Core capabilities and optional plugin packages shipped with NovaDes."""

from pathlib import Path

from .model import (
    CATEGORY_ANALYSIS,
    CATEGORY_IO,
    CATEGORY_KERNEL,
    CATEGORY_PARTS,
    CATEGORY_RENDER,
    SOURCE_OFFICIAL,
    PluginRecord,
    normalize_api_version,
    read_manifest,
)


def _builtin(plugin_id, name, description, category, version, tags=()):
    return PluginRecord(
        plugin_id=plugin_id,
        name=name,
        description=description,
        category=category,
        version=version,
        source=SOURCE_OFFICIAL,
        source_name="内置",
        builtin=True,
        locked=True,
        installed=True,
        enabled=True,
        install_size="随安装包",
        tags=list(tags),
    )


def builtin_plugins():
    """Fresh copies of the builtin catalogue (mutations stay in the store)."""
    return [
        _builtin(
            "builtin.build123d",
            "build123d 建模内核",
            "参数化实体建模内核，提供草图、特征、布尔运算与装配体 API。",
            CATEGORY_KERNEL,
            "0.10.0",
            ("建模", "内核"),
        ),
        _builtin(
            "builtin.opencascade",
            "OpenCASCADE 视口",
            "OCCT 几何内核与三维视口，负责曲面细分、着色与选择拾取。",
            CATEGORY_RENDER,
            "8.0",
            ("视口", "几何"),
        ),
        _builtin(
            "builtin.export",
            "模型导出器",
            "STEP、STL、BREP、GLTF、SVG、DXF 与工程图 PDF 导出，支持装配体批量输出。",
            CATEGORY_IO,
            "1.2.0",
            ("导出", "STEP", "STL"),
        ),
        _builtin(
            "builtin.inspector",
            "拓扑检查器",
            "检查模型的面、边、顶点，支持几何测量与视口高亮。",
            CATEGORY_ANALYSIS,
            "1.1.0",
            ("拓扑", "测量"),
        ),
        _builtin(
            "builtin.editor",
            "Python 编辑器",
            "语法高亮、自动补全、括号匹配与运行错误定位。",
            CATEGORY_IO,
            "1.4.0",
            ("编辑器",),
        ),
        _builtin(
            "builtin.fasteners",
            "标准件库",
            "常用螺栓、螺母、垫圈与轴承的参数化零件生成器。",
            CATEGORY_PARTS,
            "0.6.0",
            ("零件", "紧固件"),
        ),
    ]


def bundled_plugins():
    """Optional packages shipped beside the app, besides the locked builtins.

    Solvers are not listed here: they are machine-specific and are imported
    through the wizard, which writes them into the user's own plugin source.
    """
    root = Path(__file__).resolve().parents[1] / "assets" / "plugins"
    records = []
    for name in ("robot-simulation",):
        folder = root / name
        manifest = read_manifest(folder)
        if manifest is None:
            continue
        records.append(PluginRecord(
            plugin_id="bundled.{}".format(manifest["id"]),
            name=manifest["name"],
            description=manifest.get("description", ""),
            category=manifest.get("category", CATEGORY_ANALYSIS),
            version=manifest.get("version", "1.0.0"),
            source_name="随 NovaDes 提供",
            source_path=str(folder),
            tags=list(manifest.get("tags", ())),
            kind=manifest.get("kind", ""),
            api_version=normalize_api_version(manifest.get("api_version")),
            entry=manifest.get("entry", ""),
            executable=manifest.get("executable", ""),
            env_var=manifest.get("env_var", ""),
            capabilities=list(manifest.get("capabilities", ())),
            runtime=manifest.get("runtime", ""),
            solver_root=manifest.get("solver_root", ""),
            wsl_distro=str(manifest.get("wsl_distro") or "").strip(),
            local_executable=manifest.get("local_executable", ""),
        ))
    return records
