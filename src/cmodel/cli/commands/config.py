"""Configuration path and display commands."""

from __future__ import annotations

from argparse import Namespace

from ...app import RuntimeContext
from ...config import default_toml
from .. import style


def run(args: Namespace, context: RuntimeContext) -> int:
    """Print the config path or the default TOML document."""
    action = getattr(args, "action", None) or "path"
    if action == "path":
        style.console().print(style.accent(context.paths.config_file))
        return 0
    if action == "show":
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

        editor = os.environ.get("EDITOR", "vi")
        return subprocess.run([editor, str(context.paths.config_file)], check=False).returncode
    return 1
