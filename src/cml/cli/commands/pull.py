"""Model pull command with bounded progress updates."""

from __future__ import annotations

import argparse
import asyncio
import sys
import time

from ...app import RuntimeContext
from ...llm.models import PullProgress
from .. import style

_MIN_INTERVAL = 1 / 30
_WIDTH = 24


def _render(progress: PullProgress, position: int, *, tty: bool) -> str:
    """Render one progress update."""
    percent = progress.percent
    if percent is None:
        filled = "-" * position + ">" + "-" * (_WIDTH - position - 1)
        return f"[ {filled} ] pulling"
    count = round(percent / 100 * _WIDTH)
    bar = "#" * count + "-" * (_WIDTH - count)
    return f"[ {bar} ] {percent:.0f}%"


async def _pull(args: argparse.Namespace, context: RuntimeContext) -> None:
    """Stream pull progress to stdout at no more than 30 Hz."""
    from ...llm.client import LlmClient

    client = LlmClient(context.config.ollama.host, context.config.core.timeout_s)
    tty = sys.stdout.isatty()
    last = 0.0
    position = 0
    last_progress: PullProgress | None = None
    stream = client.pull_model(args.model)
    try:
        async for progress in stream:
            last_progress = progress
            now = time.monotonic()
            if now - last < _MIN_INTERVAL:
                continue
            last = now
            position = (position + 1) % _WIDTH
            line = _render(progress, position, tty=tty)
            style.console().print(style.info(line), end="\r" if tty else "\n")
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose is not None:
            await aclose()
    final_progress = last_progress or PullProgress(status="success", completed=100, total=100)
    final = _render(final_progress, _WIDTH - 1, tty=tty)
    style.console().print(style.ok(final))


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run the pull command."""
    try:
        asyncio.run(_pull(args, context))
    except KeyboardInterrupt:
        sys.stderr.write("\n")
        return 130
    return 0
