"""Model pull command with real, bounded progress updates."""

from __future__ import annotations

import argparse
import asyncio
import sys

from ...app import RuntimeContext
from .. import style


async def _pull(args: argparse.Namespace, context: RuntimeContext) -> None:
    """Stream pull progress to stderr at no more than 10 Hz."""
    from ..._llm.client import LlmClient

    client = LlmClient(context.config.ollama.host, context.config.core.timeout_s)
    stream = client.pull_model(args.model)
    with style.progress("pull", total_bytes=True) as bar:
        try:
            async for progress in stream:
                bar.update(
                    float(progress.completed or 0),
                    total=float(progress.total) if progress.total else None,
                )
        finally:
            aclose = getattr(stream, "aclose", None)
            if aclose is not None:
                await aclose()


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run the pull command."""
    try:
        asyncio.run(_pull(args, context))
    except KeyboardInterrupt:
        sys.stderr.write("\n")
        return 130
    return 0
