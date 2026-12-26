"""One-shot ask command with streaming, metrics, and structured output."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import Any

from ..._llm.streaming import StreamChunk, StreamMetrics
from ...app import RuntimeContext
from ...errors import LlmError
from .. import style

_ROLES = {"system", "user", "assistant", "tool"}


def _format(value: float | int | None, suffix: str = "") -> str:
    """Format a metric value without inventing missing measurements."""
    return "n/a" if value is None else f"{value:.1f}{suffix}"


def _format_count(value: int | None) -> str:
    """Format a token count without decimals."""
    return "n/a" if value is None else str(value)


def _validate_json(value: Any, schema: Mapping[str, Any]) -> str | None:
    """Validate the required subset of a JSON schema."""
    expected = schema.get("type")
    types: dict[str, type[Any] | tuple[type[Any], type[Any]]] = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "null": type(None),
    }
    if expected in types and not isinstance(value, types[expected]):
        return f"expected {expected}, got {type(value).__name__}"
    if "enum" in schema and value not in schema["enum"]:
        return "value not in enum"
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                return f"missing required key: {key}"
        for key, sub_schema in schema.get("properties", {}).items():
            if key in value:
                error = _validate_json(value[key], sub_schema)
                if error:
                    return f"{key}: {error}"
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            error = _validate_json(item, schema["items"])
            if error:
                return f"[{index}]: {error}"
    return None


def _options(args: argparse.Namespace, context: RuntimeContext) -> dict[str, Any]:
    """Build Ollama options from config and CLI flags."""
    core = context.config.core
    return {
        "keep_alive": core.keep_alive,
        "num_predict": args.max_tokens if args.max_tokens is not None else core.num_predict,
        "num_ctx": core.num_ctx,
        "temperature": core.temperature,
    }


def _metrics_line(metrics: StreamMetrics) -> str:
    """Format the exact metrics line printed to stderr."""
    snapshot = metrics.snapshot()
    tokens = _format_count(snapshot["tokens"])
    rate = _format(snapshot["tokens_per_second"])
    return (
        f"[{tokens} tok | {rate} tok/s | "
        f"ttft {_format(snapshot['ttft_s'])}s | "
        f"total {_format(snapshot['total_s'])}s]"
    )


async def _collect(
    stream: AsyncIterator[StreamChunk],
    *,
    stream_output: bool,
    metrics: StreamMetrics | None = None,
) -> tuple[str, StreamMetrics]:
    """Collect streamed text, optionally printing chunks immediately."""

    def on_token(text: str) -> None:
        if stream_output:
            style.console().print(text, end="")

    return await style.stream_tokens(stream, on_token, metrics)


async def _ask(
    args: argparse.Namespace,
    context: RuntimeContext,
    *,
    schema: dict[str, Any] | None,
    stream_output: bool,
) -> tuple[str, StreamMetrics, int]:
    """Run one ask request, with one structured-output retry."""
    from ..._llm.client import LlmClient

    core = context.config.core
    model = args.model or core.model
    system = args.system if args.system is not None else core.system
    think = core.think if args.think is None else args.think
    options = _options(args, context)
    client = LlmClient(context.config.ollama.host, core.timeout_s)
    await client.require_model(model)
    messages: list[dict[str, str]] = [{"role": "user", "content": args.prompt}]
    metrics = StreamMetrics()
    retries = 0
    text, metrics = await _collect(
        client.chat_stream(
            messages,
            model=model,
            system=system,
            options=options,
            think=think,
            format=schema,
        ),
        stream_output=stream_output and schema is None,
        metrics=metrics,
    )
    if schema is not None:
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError as exc:
            error = str(exc)
        else:
            error = _validate_json(decoded, schema) or ""
        if error:
            retries += 1
            messages.append(
                {
                    "role": "user",
                    "content": f"Previous response was invalid JSON: {error}. Return valid JSON.",
                }
            )
            text, metrics = await _collect(
                client.chat_stream(
                    messages,
                    model=model,
                    system=system,
                    options=options,
                    think=think,
                    format=schema,
                ),
                stream_output=False,
                metrics=metrics,
            )
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError as exc:
                error = str(exc)
            else:
                error = _validate_json(decoded, schema) or ""
            if error:
                raise LlmError("CML-LLM-004", f"structured output invalid: {error}")
    return text, metrics, retries


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run the ask command."""
    schema: dict[str, Any] | None = None
    if args.json_schema:
        schema = json.loads(Path(args.json_schema).read_text(encoding="utf-8"))
    stream_output = sys.stdout.isatty() if args.stream is None else bool(args.stream)

    def request() -> tuple[str, StreamMetrics, int]:
        return asyncio.run(
            _ask(args, context, schema=schema, stream_output=stream_output and not args.json)
        )

    if stream_output:
        try:
            text, metrics, retries = request()
        except KeyboardInterrupt:
            style.console(stderr=True).print(style.dim("cancelled"))
            return 130
    else:
        try:
            with style.spinner("asking", request) as requested:
                text, metrics, retries = requested
        except KeyboardInterrupt:
            style.console(stderr=True).print(style.dim("cancelled"))
            return 130
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "command": "ask",
                    "data": {"text": text, "retries": retries},
                    "error": None,
                    "metrics": metrics.snapshot(),
                }
            )
        )
    elif not stream_output:
        style.console().print(text)
    if stream_output and not args.json:
        style.console().print()
    if not getattr(args, "quiet", False):
        style.console(stderr=True).print(style.dim(_metrics_line(metrics)))
    return 0
