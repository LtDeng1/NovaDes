# -*- coding: utf-8 -*-
"""JSON schema for the ``check_acceptance`` tool parameters."""
from __future__ import annotations

KINDS = [
    "size",
    "object_size",
    "center_offset",
    "hole_diameter",
    "hole_position",
    "hole_spacing",
    "wall_thickness",
    "clearance",
    "feature_preserved",
    "solid_count",
    "object_count",
    "volume",
    "area",
    "valid",
]

PARAMETERS = {
    "type": "object",
    "properties": {
        "names": {
            "type": "array",
            "items": {"type": "string", "maxLength": 200},
            "maxItems": 20,
        },
        "criteria": {
            "type": "array",
            "minItems": 1,
            "maxItems": 40,
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": KINDS},
                    "object": {"type": "string", "maxLength": 200},
                    "axis": {"type": "string", "enum": ["x", "y", "z"]},
                    "axes": {
                        "type": "array", "minItems": 1, "maxItems": 3,
                        "items": {"type": "string", "enum": ["x", "y", "z"]},
                    },
                    "direction": {
                        "type": "string", "enum": ["positive", "negative"],
                    },
                    "value": {"type": ["number", "boolean"]},
                    "parameter": {"type": "string"},
                    "scope": {"type": "string"},
                    "tolerance": {"type": "number", "minimum": 0},
                    "mode": {
                        "type": "string",
                        "enum": ["exact", "min", "gap", "overlap"],
                    },
                    "count": {"type": "integer", "minimum": 1},
                    "count_mode": {"type": "string", "enum": ["exact", "at_least"]},
                    "through": {"type": "boolean"},
                    "depth": {"type": "number", "minimum": 0},
                    "center": {
                        "type": "array", "minItems": 3, "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "positions": {
                        "type": "array", "minItems": 1, "maxItems": 20,
                        "items": {
                            "type": "array", "minItems": 3, "maxItems": 3,
                            "items": {"type": "number"},
                        },
                    },
                    "diameter": {"type": "number", "exclusiveMinimum": 0},
                    "position_tolerance": {"type": "number", "minimum": 0},
                    "spacing": {"type": "number", "minimum": 0},
                    "spacing_tolerance": {"type": "number", "minimum": 0},
                    "between": {
                        "type": "array", "minItems": 2, "maxItems": 2,
                        "items": {"type": "string", "maxLength": 200},
                    },
                    "baseline": {
                        "type": "object",
                        "properties": {
                            "solid_count": {"type": "number", "minimum": 0},
                            "object_count": {"type": "number", "minimum": 0},
                            "hole_count": {"type": "number", "minimum": 0},
                            "volume": {"type": "number", "minimum": 0},
                            "area": {"type": "number", "minimum": 0},
                            "hole_diameters": {
                                "type": "array",
                                "items": {"type": "number", "minimum": 0},
                            },
                            "cylinder_radii": {
                                "type": "array",
                                "items": {"type": "number", "minimum": 0},
                            },
                            "bbox_size": {
                                "type": "array",
                                "items": {"type": "number"},
                            },
                        },
                        "additionalProperties": False,
                    },
                },
                "required": ["kind"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["criteria"],
    "additionalProperties": False,
}

__all__ = ["KINDS", "PARAMETERS"]