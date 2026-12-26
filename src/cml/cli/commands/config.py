"""Configuration path and display commands."""

from __future__ import annotations

from argparse import Namespace

from ...app import RuntimeContext
from ...config import default_toml


def run(args: Namespace, context: RuntimeContext) -> int:
    """Print the config path or the default TOML document."""
    action = getattr(args, "action", None) or "path"
    if action == "path":
        print(context.paths.config_file)
        return 0
    if action == "show":
        print(default_toml())
        return 0
    if action == "edit":
        import os
        import subprocess

        editor = os.environ.get("EDITOR", "vi")
        return subprocess.run([editor, str(context.paths.config_file)], check=False).returncode
    return 1
