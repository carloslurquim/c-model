"""LLM builtins using the same fast defaults as the CLI."""

from __future__ import annotations

import asyncio
from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_capability
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one llm builtin under the per-run call budget."""
    authorize_capability(context.policy, "llm")
    if context.llm_calls >= int(context.config.get("max_llm_calls", 8)):
        raise CmError("CM-E605", "llm call budget exceeded")
    from ...llm.client import LlmClient

    host = str(context.config.get("ollama_host", "http://127.0.0.1:11434"))
    model = str(context.config.get("model", "qwen3:1.7b"))
    timeout = float(context.config.get("timeout_s", 120))
    client = LlmClient(host, timeout)

    async def collect(chunks: Any) -> str:
        parts: list[str] = []
        async for chunk in chunks:
            parts.append(chunk.text)
        return "".join(parts)

    if name == "ask":
        context.llm_calls += 1
        prompt = str(args[0])
        chosen = str(args[1]) if len(args) > 1 and args[1] else model
        system = str(args[2]) if len(args) > 2 else ""
        return asyncio.run(
            collect(
                client.chat_stream(
                    [{"role": "user", "content": prompt}],
                    model=chosen,
                    system=system,
                    think=False,
                )
            )
        )
    if name == "models":
        return [item.name for item in asyncio.run(client.list_models())]
    if name == "pull":
        return asyncio.run(collect(client.pull_model(str(args[0])))) != ""
    raise CmError("CM-E504", f"unknown llm builtin: {name}")
