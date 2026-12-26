"""Token coalescing and stream metrics for Ollama responses."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class StreamChunk:
    """One text chunk plus raw metadata from the SDK."""

    text: str = ""
    is_first: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


async def coalesce(
    stream: AsyncIterator[StreamChunk], interval_ms: int = 33
) -> AsyncIterator[StreamChunk]:
    """Emit the first token immediately and flush the rest at a bounded rate."""
    interval = interval_ms / 1000
    loop = asyncio.get_running_loop()
    pending: list[str] = []
    meta: dict[str, Any] = {}
    first_sent = False
    deadline: float | None = None
    iterator = stream.__aiter__()
    next_chunk: asyncio.Future[StreamChunk] | None = None
    while True:
        timeout = None if deadline is None else max(0.0, deadline - loop.time())
        try:
            if next_chunk is None:
                next_chunk = asyncio.ensure_future(iterator.__anext__())
            done, _ = await asyncio.wait({next_chunk}, timeout=timeout)
            if not done:
                raise TimeoutError
            chunk = next_chunk.result()
            next_chunk = None
        except StopAsyncIteration:
            if pending:
                yield StreamChunk("".join(pending), meta=meta)
            return
        except TimeoutError:
            if pending:
                yield StreamChunk("".join(pending), meta=meta)
                pending.clear()
                meta = {}
            deadline = None
            continue
        except GeneratorExit:
            if next_chunk is not None:
                next_chunk.cancel()
                await asyncio.gather(next_chunk, return_exceptions=True)
            raise
        except BaseException:
            if next_chunk is not None:
                next_chunk.cancel()
            raise
        if chunk.meta:
            meta.update(chunk.meta)
        if not chunk.text:
            continue
        if not first_sent:
            first_sent = True
            yield StreamChunk(chunk.text, is_first=True, meta=dict(chunk.meta))
            continue
        pending.append(chunk.text)
        if deadline is None:
            deadline = loop.time() + interval


class StreamMetrics:
    """Track time to first token, chunk counts, and final SDK metadata."""

    def __init__(self, *, clock: Any = time.monotonic) -> None:
        self._clock = clock
        self.started = 0.0
        self.first_token: float | None = None
        self.chunks = 0
        self.chars = 0
        self.last_meta: dict[str, Any] = {}

    def start(self) -> None:
        """Start the measurement window."""
        self.started = float(self._clock())

    def observe(self, chunk: StreamChunk) -> None:
        """Record one raw SDK chunk."""
        if chunk.meta:
            self.last_meta.update(chunk.meta)
        if not chunk.text:
            return
        self.chunks += 1
        self.chars += len(chunk.text)
        if self.first_token is None:
            self.first_token = float(self._clock())

    @property
    def ttft_s(self) -> float | None:
        """Return seconds to first token, when observed."""
        if self.first_token is None:
            return None
        return self.first_token - self.started

    @property
    def total_s(self) -> float:
        """Return elapsed seconds since start."""
        return float(self._clock()) - self.started

    @property
    def tokens(self) -> int | None:
        """Return evaluated token count from final metadata."""
        value = self.last_meta.get("eval_count")
        return value if isinstance(value, int) and value >= 0 else None

    @property
    def tokens_per_second(self) -> float | None:
        """Return evaluated tokens per second, when metadata allows it."""
        tokens = self.tokens
        duration = self.last_meta.get("eval_duration")
        if tokens is None or not isinstance(duration, (int, float)) or duration <= 0:
            return None
        return tokens * 1_000_000_000 / duration

    def snapshot(self) -> dict[str, Any]:
        """Return a serialization-friendly metrics snapshot."""
        return {
            "tokens": self.tokens,
            "tokens_per_second": self.tokens_per_second,
            "ttft_s": self.ttft_s,
            "total_s": self.total_s,
            "chunks": self.chunks,
            "chars": self.chars,
        }
