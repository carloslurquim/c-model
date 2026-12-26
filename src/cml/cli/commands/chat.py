"""Interactive non-TUI chat REPL."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING

from ...app import RuntimeContext
from ...errors import CmlError
from ...llm.streaming import StreamChunk, StreamMetrics, coalesce
from .. import style

if TYPE_CHECKING:
    from ...llm.client import LlmClient

_HELP = """Commands:
/exit, /quit  leave the REPL
/model NAME   change model
/system TEXT  change system prompt
/clear        clear conversation
/help         show this help"""


def append_history(path: Path, lines: list[str]) -> None:
    """Append lines to chat history, retaining the last 500 lines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    updated = (existing + lines)[-500:]
    path.write_text("\n".join(updated) + ("\n" if updated else ""), encoding="utf-8")


async def _observed(
    stream: AsyncIterator[StreamChunk], metrics: StreamMetrics
) -> AsyncIterator[StreamChunk]:
    """Observe raw chunks while yielding them to the coalescer."""
    async for chunk in stream:
        metrics.observe(chunk)
        yield chunk


async def _reply(
    client: LlmClient,
    messages: list[dict[str, str]],
    *,
    model: str,
    system: str,
    options: dict[str, object],
) -> tuple[str, StreamMetrics]:
    """Stream one reply and return the text and metrics."""
    metrics = StreamMetrics()
    metrics.start()
    parts: list[str] = []
    stream: AsyncIterator[StreamChunk] = client.chat_stream(
        messages, model=model, system=system, options=options, think=False
    )
    try:
        async for chunk in coalesce(_observed(stream, metrics)):
            parts.append(chunk.text)
            style.console().print(chunk.text, end="")
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose is not None:
            await aclose()
    style.console().print()
    return "".join(parts), metrics


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run a line-oriented chat REPL."""
    core = context.config.core
    model = args.model or core.model
    system = core.system
    messages: list[dict[str, str]] = []
    history_path = context.paths.data_dir / "chat_history"
    from ...llm.client import LlmClient

    client = LlmClient(context.config.ollama.host, core.timeout_s)
    options = {
        "keep_alive": core.keep_alive,
        "num_predict": core.num_predict,
        "num_ctx": core.num_ctx,
        "temperature": core.temperature,
    }
    while True:
        try:
            line = input("cml> ")
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print()
            continue
        text = line.strip()
        if not text:
            continue
        if text in {"/exit", "/quit"}:
            return 0
        if text == "/help":
            print(_HELP)
            continue
        if text == "/clear":
            messages.clear()
            print("conversation cleared")
            continue
        if text.startswith("/model "):
            model = text.split(maxsplit=1)[1]
            print(f"model: {model}")
            continue
        if text.startswith("/system "):
            system = text.split(maxsplit=1)[1]
            print("system prompt updated")
            continue
        if text.startswith("/"):
            print(f"unknown command: {text.split()[0]}")
            continue
        messages.append({"role": "user", "content": text})
        append_history(history_path, [f"> {text}"])
        try:
            reply, _ = asyncio.run(
                _reply(client, messages, model=model, system=system, options=options)
            )
        except KeyboardInterrupt:
            style.console(stderr=True).print(style.dim("interrupted"))
            continue
        except CmlError as exc:
            style.print_error(exc.code, exc.message)
            continue
        messages.append({"role": "assistant", "content": reply})
        append_history(history_path, [reply])
