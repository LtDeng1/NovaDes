# -*- coding: utf-8 -*-
"""Optional SPH simulation support (src2 solver through WSL)."""
from .analysis import BACKENDS, INSTALL_HINT, NOTES, analyze_sph
from .common import SphError
from .curved_walls import facet_cylinder
from .deck import DamStudy, generate_dam_deck, parse_dam_study, write_case_dir
from .deck_geometry import generate_geometry_deck
from .deck_solid import generate_solid_deck
from .discovery import find_sph, probe_capabilities
from .frame_io import read_frame_file, read_frame_index, resolve_output_dir
from .geometry_case import prepare_geometry_case
from .geometry_study import MAX_RIGID_WALLS, GeometryStudy, parse_geometry_study
from .jobs import SphJobManager, get_manager
from .materials import FLUID_PRESETS, material_cards, preset_names, resolve_material
from .monitor import judge_run, judge_validate, parse_progress
from .node_sets import node_set_cards, parse_node_sets, select_uids
from .particles import fill_shape, particle_mass
from .pipeline import run_prepared_case
from .post import build_summary
from .post_mpi import build_summary_mpi, read_mpi_energy, read_mpi_frames
from .restart import (
    DEFAULT_CHECKPOINT_INTERVAL,
    apply_restart,
    enable_checkpoints,
    last_checkpoint,
    last_mpi_checkpoint,
)
from .runner import run_sph
from .solid_materials import (
    SOLID_PRESETS,
    is_solid_material,
    resolve_solid_material,
    solid_material_cards,
    solid_preset_names,
)
from .stl_source import load_stl_solid
from .viz import FIELDS, frame_cloud
from .vtk_reader import read_vtk_frame
from .vtk_xml_reader import read_mpi_frame, read_pvtu_frame, read_vtu_piece
from .wall_mapping import map_walls
from .walls import wall_cards

__all__ = [
    "BACKENDS",
    "DEFAULT_CHECKPOINT_INTERVAL",
    "DamStudy",
    "FIELDS",
    "FLUID_PRESETS",
    "GeometryStudy",
    "INSTALL_HINT",
    "MAX_RIGID_WALLS",
    "NOTES",
    "SphError",
    "SphJobManager",
    "SOLID_PRESETS",
    "analyze_sph",
    "apply_restart",
    "build_summary",
    "build_summary_mpi",
    "enable_checkpoints",
    "facet_cylinder",
    "fill_shape",
    "find_sph",
    "frame_cloud",
    "generate_dam_deck",
    "generate_geometry_deck",
    "generate_solid_deck",
    "get_manager",
    "is_solid_material",
    "judge_run",
    "judge_validate",
    "last_checkpoint",
    "last_mpi_checkpoint",
    "load_stl_solid",
    "map_walls",
    "material_cards",
    "node_set_cards",
    "parse_dam_study",
    "parse_geometry_study",
    "parse_node_sets",
    "parse_progress",
    "particle_mass",
    "prepare_geometry_case",
    "preset_names",
    "probe_capabilities",
    "read_frame_file",
    "read_frame_index",
    "read_mpi_energy",
    "read_mpi_frame",
    "read_mpi_frames",
    "read_pvtu_frame",
    "read_vtk_frame",
    "read_vtu_piece",
    "resolve_output_dir",
    "resolve_material",
    "resolve_solid_material",
    "run_prepared_case",
    "run_sph",
    "select_uids",
    "solid_material_cards",
    "solid_preset_names",
    "wall_cards",
    "write_case_dir",
]