# -*- coding: utf-8 -*-
"""Named execution-policy bundles for the built-in tool specs.

Each tool opts into one bundle explicitly (``**READ`` etc.).  Keeping the
bundles here makes timeout, cancellation, side-effect scope, execution lane
and output budget visible in one place instead of scattering magic numbers
through the specs.
"""
from __future__ import annotations

from ..contracts import (
    DEFAULT_TOOL_OUTPUT_CHARS,
    ToolCancelMode,
    ToolCancellationPolicy,
    ToolExecutionMode,
    ToolSideEffectScope,
    ToolTimeoutPolicy,
)

_MAX = DEFAULT_TOOL_OUTPUT_CHARS

# In-memory/CAD reads: they touch Qt widgets, so they stay on the UI thread.
READ = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=30.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Plain file reads run on the agent worker thread.
FILE_READ = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=60.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# File traversal/search: worker lane and cancellable via ToolContext.cancel.
READ_SLOW = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=120.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Geometry inspection runs metrics on the CAD service thread after a UI
# snapshot; the service loop polls cancel between objects.
INSPECT = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.SERVICE,
    timeout=ToolTimeoutPolicy(seconds=300.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Writes to the editor document must stay on the Qt main thread.
EDITOR_WRITE = dict(
    side_effect_scope=ToolSideEffectScope.EDITOR,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=60.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Script execution: the CAD worker polls the cancel event; the editor and
# viewport updates it triggers stay on the UI thread.
RUN = dict(
    side_effect_scope=ToolSideEffectScope.PROCESS,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=900.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Model export: the UI takes a shape snapshot, the file write runs on SERVICE.
EXPORT = dict(
    side_effect_scope=ToolSideEffectScope.WORKSPACE,
    execution=ToolExecutionMode.SERVICE,
    timeout=ToolTimeoutPolicy(seconds=300.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Optional external FEA writes a deck under the workspace and runs the solver.
FEA = dict(
    side_effect_scope=ToolSideEffectScope.PROCESS,
    execution=ToolExecutionMode.SERVICE,
    timeout=ToolTimeoutPolicy(seconds=900.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Optional external SPH writes a case under the workspace and runs the
# solver inside WSL; explicit dynamics can run much longer than static FEA.
SPH = dict(
    side_effect_scope=ToolSideEffectScope.PROCESS,
    execution=ToolExecutionMode.SERVICE,
    timeout=ToolTimeoutPolicy(seconds=3600.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# SPH frame display parses a VTK frame and shows an AIS point cloud in the
# OCCT viewport; it writes nothing, but must stay on the UI thread.
SPH_VIEW = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=120.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Starting an async SPH job snapshots geometry on the service lane, then
# spawns a background solve thread and returns immediately with a job id.
SPH_JOB_START = dict(
    side_effect_scope=ToolSideEffectScope.PROCESS,
    execution=ToolExecutionMode.SERVICE,
    timeout=ToolTimeoutPolicy(seconds=120.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Polling/listing jobs only reads the in-memory manager and its disk index.
SPH_JOB_QUERY = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=30.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Cancelling a job signals its cancel event; the job thread kills the solver.
SPH_JOB_CANCEL = dict(
    side_effect_scope=ToolSideEffectScope.PROCESS,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=30.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Plain text files under the workspace root: pure file I/O, worker lane.
WORKSPACE_WRITE = dict(
    side_effect_scope=ToolSideEffectScope.WORKSPACE,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=60.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Checkpoint restore rewrites the editor and the project files it covers.
CHECKPOINT = dict(
    side_effect_scope=ToolSideEffectScope.WORKSPACE,
    execution=ToolExecutionMode.UI,
    # A restore can re-run the restored script, so it inherits the run budget.
    timeout=ToolTimeoutPolicy(seconds=900.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.POLL),
    max_output_chars=_MAX,
)

# Listing checkpoint metadata is a session-file read; only the read moves off
# the UI thread, because restoring also rewrites the editor.
CHECKPOINT_READ = dict(
    side_effect_scope=ToolSideEffectScope.SESSION,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=30.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Skill lookup reads workspace files and never touches a widget.
SKILL = dict(
    side_effect_scope=ToolSideEffectScope.NONE,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=15.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

PLAN = dict(
    side_effect_scope=ToolSideEffectScope.SESSION,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=10.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Viewport capture reads the Qt/OCCT canvas and writes one PNG to the workspace.
VIEWPORT = dict(
    side_effect_scope=ToolSideEffectScope.WORKSPACE,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=30.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

# Reading an artifact is plain session-file I/O, never the workspace.
ARTIFACT_READ = dict(
    side_effect_scope=ToolSideEffectScope.SESSION,
    execution=ToolExecutionMode.WORKER,
    timeout=ToolTimeoutPolicy(seconds=30.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    max_output_chars=_MAX,
)

__all__ = [
    "ARTIFACT_READ",
    "CHECKPOINT",
    "CHECKPOINT_READ",
    "EDITOR_WRITE",
    "EXPORT",
    "FEA",
    "FILE_READ",
    "INSPECT",
    "PLAN",
    "READ",
    "READ_SLOW",
    "RUN",
    "SKILL",
    "SPH",
    "SPH_JOB_CANCEL",
    "SPH_JOB_QUERY",
    "SPH_JOB_START",
    "SPH_VIEW",
    "VIEWPORT",
    "WORKSPACE_WRITE",
]