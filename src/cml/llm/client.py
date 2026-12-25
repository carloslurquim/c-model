"""Async Ollama client wrapper with typed errors and deterministic cleanup."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any

from ..errors import LlmError
from .models import (
    ModelDetail,
    ModelInfo,
    ModelRegistry,
    PullProgress,
    RunningModel,
    model_detail_from_response,
)
from .streaming import StreamChunk

_NO_PROXY_HOSTS = ("localhost", "127.0.0.1", "::1")


def ensure_no_proxy() -> None:
    """Add loopback hosts to NO_PROXY and no_proxy without dropping entries."""
    values = [os.environ.get(name, "") for name in ("NO_PROXY", "no_proxy")]
    hosts = [host.strip() for value in values for host in value.split(",") if host.strip()]
    lower = {host.lower() for host in hosts}
    unique: list[str] = []
    seen: set[str] = set()
    for host in hosts:
        key = host.lower()
        if key not in seen:
            seen.add(key)
            unique.append(host)
    for host in _NO_PROXY_HOSTS:
        if host not in lower:
            unique.append(host)
            lower.add(host)
    combined = ",".join(unique)
    os.environ["NO_PROXY"] = combined
    os.environ["no_proxy"] = combined


def _field(value: Any, name: str) -> Any:
    """Read a field from an SDK object or mapping."""
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)


def _meta(response: Any) -> dict[str, Any]:
    """Extract stream timing metadata from an SDK response."""
    names = (
        "eval_count",
        "eval_duration",
        "load_duration",
        "total_duration",
        "prompt_eval_count",
        "done_reason",
    )
    return {name: _field(response, name) for name in names if _field(response, name) is not None}


def _text(response: Any) -> str:
    """Extract generated text from a chat or generate response."""
    message = _field(response, "message")
    content = _field(message, "content") if message is not None else None
    if isinstance(content, str):
        return content
    generated = _field(response, "response")
    return generated if isinstance(generated, str) else ""


def _is_not_found(exc: Exception) -> bool:
    """Return True when an SDK error denotes a missing model."""
    status = _field(exc, "status_code")
    if isinstance(status, int) and status == 404:
        return True
    return "not found" in str(exc).lower()


def _map_error(exc: Exception, action: str) -> LlmError:
    """Map an SDK exception to a C-Model typed error."""
    name = type(exc).__name__.lower()
    if "cancel" in name:
        raise asyncio.CancelledError from exc
    if "connect" in name or "timeout" in name or "network" in name or "unavailable" in name:
        return LlmError("CML-LLM-001", f"ollama unavailable during {action}: {exc}")
    if _is_not_found(exc):
        return LlmError("CML-LLM-002", f"model not found during {action}: {exc}")
    return LlmError("CML-LLM-003", f"{action} failed: {exc}")


async def _close_stream(stream: Any) -> None:
    """Close an SDK async stream when it supports closing."""
    aclose = getattr(stream, "aclose", None)
    if aclose is not None:
        await aclose()


class LlmClient:
    """Async wrapper around ollama.AsyncClient."""

    def __init__(self, host: str, timeout_s: float) -> None:
        ensure_no_proxy()
        import ollama

        self._client = ollama.AsyncClient(host=host, timeout=timeout_s)
        self.host = host
        self.registry = ModelRegistry(host, self.list_models, self.show_model)

    async def list_models(self) -> list[ModelInfo]:
        """List installed models."""
        try:
            response = await self._client.list()
        except Exception as exc:
            raise _map_error(exc, "list") from exc
        models = _field(response, "models") or []
        return [ModelInfo.from_response(model) for model in models]

    async def show_model(self, name: str) -> ModelDetail:
        """Show model metadata and capabilities."""
        try:
            response = await self._client.show(name)
        except Exception as exc:
            raise _map_error(exc, "show") from exc
        return model_detail_from_response(name, response)

    async def require_model(self, name: str) -> ModelInfo:
        """Require a model to be installed."""
        return await self.registry.require_model(name)

    async def has_thinking(self, name: str) -> bool:
        """Return True when the model reports thinking support."""
        return await self.registry.has_thinking(name)

    async def delete_model(self, name: str) -> bool:
        """Delete a model and invalidate cached metadata."""
        try:
            await self._client.delete(name)
        except Exception as exc:
            raise _map_error(exc, "delete") from exc
        self.registry.invalidate()
        return True

    async def copy_model(self, source: str, destination: str) -> bool:
        """Copy a model and invalidate cached metadata."""
        try:
            await self._client.copy(source, destination)
        except Exception as exc:
            raise _map_error(exc, "copy") from exc
        self.registry.invalidate()
        return True

    async def ps(self) -> list[RunningModel]:
        """List loaded models."""
        try:
            response = await self._client.ps()
        except Exception as exc:
            raise _map_error(exc, "ps") from exc
        models = _field(response, "models") or []
        return [RunningModel.from_response(model) for model in models]

    async def chat_stream(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str,
        system: str = "",
        options: Mapping[str, Any] | None = None,
        think: bool | None = None,
        format: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream chat response chunks from Ollama."""
        request_options = dict(options or {})
        keep_alive = request_options.pop("keep_alive", None)
        request_messages: list[Mapping[str, Any]] = list(messages)
        if system:
            request_messages.insert(0, {"role": "system", "content": system})
        request: dict[str, Any] = {
            "model": model,
            "messages": request_messages,
            "stream": True,
            "options": request_options,
        }
        if think is not None:
            request["think"] = think
        if keep_alive is not None:
            request["keep_alive"] = keep_alive
        if format is not None:
            request["format"] = format
        try:
            stream = await self._client.chat(**request)
        except Exception as exc:
            raise _map_error(exc, "chat") from exc
        try:
            async for response in stream:
                yield StreamChunk(text=_text(response), meta=_meta(response))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise _map_error(exc, "chat") from exc
        finally:
            await _close_stream(stream)

    async def generate_stream(
        self,
        prompt: str,
        *,
        model: str,
        system: str = "",
        options: Mapping[str, Any] | None = None,
        think: bool | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream generate response chunks from Ollama."""
        request_options = dict(options or {})
        keep_alive = request_options.pop("keep_alive", None)
        request: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "system": system,
            "stream": True,
            "options": request_options,
        }
        if think is not None:
            request["think"] = think
        if keep_alive is not None:
            request["keep_alive"] = keep_alive
        try:
            stream = await self._client.generate(**request)
        except Exception as exc:
            raise _map_error(exc, "generate") from exc
        try:
            async for response in stream:
                yield StreamChunk(text=_text(response), meta=_meta(response))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise _map_error(exc, "generate") from exc
        finally:
            await _close_stream(stream)

    async def pull_model(self, name: str) -> AsyncIterator[PullProgress]:
        """Stream pull progress and invalidate capability metadata on completion."""
        try:
            stream = await self._client.pull(name, stream=True)
        except Exception as exc:
            raise _map_error(exc, "pull") from exc
        try:
            async for response in stream:
                yield PullProgress(
                    status=str(_field(response, "status") or ""),
                    completed=_field(response, "completed"),
                    total=_field(response, "total"),
                    digest=_field(response, "digest"),
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise _map_error(exc, "pull") from exc
        finally:
            await _close_stream(stream)
            self.registry.invalidate()
