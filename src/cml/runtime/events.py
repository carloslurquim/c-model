"""Bounded in-process event bus."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

_MAX_EVENTS = 2000


@dataclass(frozen=True, slots=True)
class Event:
    """One runtime event."""

    kind: str
    payload: dict[str, Any] = field(default_factory=dict)


class EventBus:
    """Queue with drop-oldest policy for high-volume log events."""

    def __init__(self, maxsize: int = 256) -> None:
        self.queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=maxsize)
        self.dropped = 0

    def publish(self, event: Event) -> None:
        """Publish one event, dropping the oldest when full."""
        if self.queue.full():
            self.queue.get_nowait()
            self.dropped += 1
        self.queue.put_nowait(event)

    async def listen(self) -> AsyncIterator[Event]:
        """Yield events until cancelled."""
        while True:
            yield await self.queue.get()
