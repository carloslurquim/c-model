"""Typed model metadata, capability detection, and short-lived caching."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ..errors import LlmError


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """A model reported by the Ollama registry."""

    name: str
    size: int | None = None
    modified_at: str | None = None
    digest: str | None = None

    @classmethod
    def from_response(cls, value: Any) -> ModelInfo:
        """Convert an SDK response object into a plain typed value."""
        name = _string(_field(value, "name")) or _string(_field(value, "model")) or ""
        return cls(
            name=name,
            size=_integer(_field(value, "size")),
            modified_at=_string(_field(value, "modified_at")),
            digest=_string(_field(value, "digest")),
        )


@dataclass(frozen=True, slots=True)
class ModelDetail:
    """Detailed model metadata and capabilities."""

    name: str
    caps: frozenset[str]
    details: Mapping[str, Any]
    modified_at: str | None = None

    def has_thinking(self) -> bool:
        """Return True when the model reports thinking support."""
        return "thinking" in self.caps

    def capabilities(self) -> frozenset[str]:
        """Return the model capability set."""
        return self.caps


@dataclass(frozen=True, slots=True)
class RunningModel:
    """A model currently loaded by Ollama."""

    name: str
    size: int | None = None
    size_vram: int | None = None
    digest: str | None = None

    @classmethod
    def from_response(cls, value: Any) -> RunningModel:
        """Convert an SDK response object into a plain typed value."""
        return cls(
            name=_string(_field(value, "name")) or _string(_field(value, "model")) or "",
            size=_integer(_field(value, "size")),
            size_vram=_integer(_field(value, "size_vram")),
            digest=_string(_field(value, "digest")),
        )


@dataclass(frozen=True, slots=True)
class PullProgress:
    """One progress event from a model pull."""

    status: str
    completed: int | None = None
    total: int | None = None
    digest: str | None = None

    @property
    def percent(self) -> float | None:
        """Return a determinate percentage when total bytes are known."""
        if self.total is None or self.total <= 0 or self.completed is None:
            return None
        return min(100.0, max(0.0, self.completed * 100.0 / self.total))


def _field(value: Any, name: str) -> Any:
    """Read a field from an object or mapping."""
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)


def _string(value: Any) -> str | None:
    """Return a string value or None."""
    if isinstance(value, str):
        return value
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        formatted = isoformat()
        return formatted if isinstance(formatted, str) else None
    return None


def _integer(value: Any) -> int | None:
    """Return an integer value or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _string_set(value: Any) -> frozenset[str]:
    """Return a string set from a sequence or scalar."""
    if value is None:
        return frozenset()
    if isinstance(value, str):
        return frozenset({value})
    if isinstance(value, (list, tuple, set, frozenset)):
        return frozenset(item for item in value if isinstance(item, str))
    return frozenset()


class ModelRegistry:
    """Registry with a 60-second per-host capability cache."""

    def __init__(
        self,
        host: str,
        list_models: Callable[[], Awaitable[list[ModelInfo]]],
        show_model: Callable[[str], Awaitable[ModelDetail]],
        *,
        ttl_s: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.host = host
        self._list_models = list_models
        self._show_model = show_model
        self._ttl_s = ttl_s
        self._clock = clock
        self._cache: dict[str, tuple[float, ModelDetail]] = {}

    async def list(self) -> list[ModelInfo]:
        """List installed models."""
        return await self._list_models()

    async def detail(self, name: str) -> ModelDetail:
        """Return model detail, cached for 60 seconds per host."""
        cached = self._cache.get(self.host)
        now = self._clock()
        if cached is not None and now - cached[0] < self._ttl_s and cached[1].name == name:
            return cached[1]
        detail = await self._show_model(name)
        self._cache[self.host] = (now, detail)
        return detail

    async def has_thinking(self, name: str) -> bool:
        """Return True when the named model reports thinking support."""
        return (await self.detail(name)).has_thinking()

    async def require_model(self, name: str) -> ModelInfo:
        """Return a model by name or raise a typed not-found error."""
        for model in await self._list_models():
            if model.name == name:
                return model
        raise LlmError("CML-LLM-002", f"model not found: {name}")

    def invalidate(self) -> None:
        """Drop cached capability data after pull or delete."""
        self._cache.pop(self.host, None)


def model_detail_from_response(name: str, value: Any) -> ModelDetail:
    """Convert an SDK show response into a plain typed value."""
    details = _field(value, "details")
    return ModelDetail(
        name=name,
        caps=_string_set(_field(value, "capabilities")),
        details=details if isinstance(details, Mapping) else {},
        modified_at=_string(_field(value, "modified_at")),
    )
