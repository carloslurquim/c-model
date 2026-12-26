"""Experiment flag listing and configuration editing."""

from __future__ import annotations

import argparse
from pathlib import Path

from ...app import RuntimeContext
from ...errors import CmError
from ...experiments import EXPERIMENTS, RISK


def _read(path: Path) -> str:
    """Read the configuration file."""
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _set_flag(path: Path, name: str, value: bool) -> None:
    """Set one experiment flag in the user configuration."""
    text = _read(path)
    if "[experiments]" not in text:
        text += "\n[experiments]\n"
    lines = text.splitlines()
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith(f"{name} ="):
            lines[index] = f"{name} = {str(value).lower()}"
            replaced = True
    if not replaced:
        section = lines.index("[experiments]") + 1
        lines.insert(section, f"{name} = {str(value).lower()}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """List or update experiment flags."""
    action = getattr(args, "action", None) or "list"
    if action == "list":
        for name, description in EXPERIMENTS.items():
            enabled = getattr(context.config.experiments, name)
            print(f"{name}\t{RISK[name]}\t{'on' if enabled else 'off'}\t{description}")
        return 0
    name = str(args.name)
    if name not in EXPERIMENTS:
        raise CmError("CM-E702", f"unknown experiment: {name}")
    config_path = context.config.config_path or context.paths.config_file
    _set_flag(config_path, name, action == "enable")
    print(f"{action}: {name}")
    return 0
