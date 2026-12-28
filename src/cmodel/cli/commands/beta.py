"""Beta command surface, enabled by [experiments] beta = true."""

from __future__ import annotations

import argparse

from ...app import RuntimeContext
from ...errors import CmlError
from .. import style
from ..output import emit_json


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Print Beta environment inspection as stable JSON."""
    if not context.config.experiments.beta:
        raise CmlError(
            "CML-E010", "beta is experimental; set [experiments] beta = true", exit_code=3
        )
    from ...beta import inspect_environment

    data = inspect_environment(context.paths.config_file)
    if getattr(args, "json", False):
        emit_json("beta", data=data)
    else:
        style.console().print_json(data=data)
    return 0
