"""Snapshot host solver settings before a toolbox call or background job."""

from ..contracts import ToolContext


def solver_options(ctx: ToolContext, options: dict, family: str) -> dict:
    provider = getattr(ctx.cad, f"{family}_solver_plugins", None)
    if not callable(provider):
        return options
    ui_call = getattr(ctx.service, "ui_call", None)
    plugins = ui_call(provider) if callable(ui_call) else provider()
    return {**options, "plugin_solvers": plugins} if plugins else options
