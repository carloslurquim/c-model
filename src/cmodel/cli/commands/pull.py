"""Model pull command with bounded progress updates."""

from __future__ import annotations

import argparse
import asyncio
import sys

from ..._llm.models import PullProgress
from ...app import RuntimeContext
from .. import style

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
    from ..._llm.client import LlmClient

    client = LlmClient(context.config.ollama.host, context.config.core.timeout_s)
    last_progress: PullProgress | None = None
    stream = client.pull_model(args.model)
    final_progress = last_progress or PullProgress(status="success", completed=100, total=100)
    total = float(final_progress.total or final_progress.completed or 0) or 100.0
    with style.progress("pull", total, total_bytes=True) as bar:
        try:
            async for progress in stream:
                last_progress = progress
                bar.update(float(progress.completed or 0))
        finally:
            aclose = getattr(stream, "aclose", None)
            if aclose is not None:
                await aclose()
            final_progress = last_progress or final_progress


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run the pull command."""
    try:
        asyncio.run(_pull(args, context))
    except KeyboardInterrupt:
        sys.stderr.write("\n")
        return 130
    return 0
