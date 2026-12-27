"""Experiment flag listing and configuration editing."""

from __future__ import annotations

import argparse
from pathlib import Path

from ...app import RuntimeContext
from ...errors import CmlError
from ...experiments import EXPERIMENTS, RISK
from .. import style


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
        rows = [
            [
                name,
                RISK[name],
                "on" if getattr(context.config.experiments, name) else "off",
                description,
            ]
            for name, description in EXPERIMENTS.items()
        ]
        headers = ["NAME", "RISK", "STATE", "DESCRIPTION"]
        style.console().print(style.info(style.plain_table(headers, rows)))
        return 0
    if action == "show":
        values = {
            name: getattr(context.config.experiments, name) for name in EXPERIMENTS
        }
        if getattr(args, "json", False):
            from ..output import emit_json

            emit_json("experiments", data=values)
        else:
            for name, value in values.items():
                style.console().print(style.info(f"{name}: {'on' if value else 'off'}"))
        return 0
    name = str(args.name)
    if name not in EXPERIMENTS:
        raise CmlError("CML-CFG-001", f"unknown experiment: {name}")
    config_path = context.config.config_path or context.paths.config_file
    _set_flag(config_path, name, action == "enable")
    style.print_ok(f"{action}: {name}")
    return 0
