"""Configuration path and display commands."""

from __future__ import annotations

from argparse import Namespace

from ...app import RuntimeContext
from ...config import default_toml
from ...errors import CmlError
from .. import style
from ..output import emit_json


def run(args: Namespace, context: RuntimeContext) -> int:
    """Print the config path or the default TOML document."""
    action = getattr(args, "action", None) or "path"
    as_json = bool(getattr(args, "json", False))
    if action == "path":
        if as_json:
            emit_json("config", data={"path": str(context.paths.config_file)})
            return 0
        print(context.paths.config_file)
        return 0
    if action == "show":
        if as_json:
            emit_json("config", data={"toml": default_toml()})
            return 0
        for line in default_toml().splitlines():
            if line.startswith("["):
                style.console().print(style.accent(line))
            elif line:
                style.console().print(style.info(line))
            else:
                style.console().print()
        return 0
    if action == "edit":
        import os
        import subprocess

        if as_json:
            raise CmlError(
                "CML-CFG-005",
                "config edit does not support --json; use config show or edit the file directly",
                exit_code=1,
            )
        editor = os.environ.get("EDITOR", "vi")
        return subprocess.run([editor, str(context.paths.config_file)], check=False).returncode
    return 1
