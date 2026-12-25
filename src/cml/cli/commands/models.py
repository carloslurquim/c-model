"""Model registry commands with lazy rich table rendering."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from ...app import RuntimeContext
from ...errors import LlmError


def _plain_table(headers: list[str], rows: list[list[str]]) -> None:
    """Print a fixed-width table without third-party rendering."""
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    print("  ".join(header.ljust(widths[i]) for i, header in enumerate(headers)))
    for row in rows:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def _table(headers: list[str], rows: list[list[str]], args: argparse.Namespace) -> None:
    """Render a table with rich on a TTY and plain text otherwise."""
    if not sys.stdout.isatty() or getattr(args, "plain", False) or getattr(args, "no_color", False):
        _plain_table(headers, rows)
        return
    from rich.console import Console
    from rich.table import Table

    table = Table()
    for header in headers:
        table.add_column(header)
    for row in rows:
        table.add_row(*row)
    Console().print(table)


async def _registry(args: argparse.Namespace, context: RuntimeContext) -> dict[str, object]:
    """Execute a model registry action."""
    from ...llm.client import LlmClient

    client = LlmClient(context.config.ollama.host, context.config.core.timeout_s)
    action = getattr(args, "action", None) or "list"
    if args.command == "ps":
        action = "ps"
    if args.command == "rm":
        action = "rm"
    if args.command == "model" and action == "show" and getattr(args, "name", None) is None:
        action = "list"
    if action == "list":
        models = await client.list_models()
        _table(
            ["NAME", "SIZE", "DIGEST"],
            [[m.name, str(m.size or 0), m.digest or ""] for m in models],
            args,
        )
        return {"models": [m.name for m in models]}
    if action == "show":
        name = getattr(args, "name", "")
        detail = await client.show_model(name)
        thinking = await client.has_thinking(name)
        _table(
            ["NAME", "CAPABILITIES", "THINKING"],
            [[name, ",".join(sorted(detail.capabilities())), "yes" if thinking else "no"]],
            args,
        )
        return {"name": name, "capabilities": sorted(detail.capabilities())}
    if action == "rm":
        name = getattr(args, "name", None) or getattr(args, "model", "")
        deleted = await client.delete_model(name)
        print(f"deleted: {name}")
        return {"deleted": deleted}
    if action == "ps":
        running = await client.ps()
        _table(
            ["NAME", "SIZE", "VRAM"],
            [[m.name, str(m.size or 0), str(m.size_vram or 0)] for m in running],
            args,
        )
        return {"models": [m.name for m in running]}
    if action == "copy":
        source = getattr(args, "source", "")
        destination = getattr(args, "destination", "")
        await client.copy_model(source, destination)
        print(f"copied: {source} -> {destination}")
        return {"copied": True}
    raise LlmError("CML-LLM-003", f"unknown model action: {action}")


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run a model registry command."""
    data = asyncio.run(_registry(args, context))
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "ok": True,
                    "command": "models",
                    "data": data,
                    "error": None,
                    "metrics": {},
                }
            )
        )
    return 0
