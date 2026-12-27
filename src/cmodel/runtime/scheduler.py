"""Five-field cron and interval scheduler with an injectable clock."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from .schedule import Schedule
from .store import Store
from .tasks import TaskService


class Scheduler:
    """Fire due tasks and persist every run."""

    def __init__(
        self,
        store: Store,
        service: TaskService,
        *,
        clock: Callable[[], float] = time.time,
        jitter_s: float = 30.0,
    ) -> None:
        self.store = store
        self.service = service
        self.clock = clock
        self.jitter_s = jitter_s
        self.next: dict[str, float] = {}

    def due(self, moment: float | None = None) -> list[str]:
        """Return enabled tasks whose next fire time has passed."""
        now = self.clock() if moment is None else moment
        due: list[str] = []
        for task in self.service.list_tasks():
            if not task.enabled:
                continue
            deadline = self.next.get(task.name)
            if deadline is None:
                deadline = self._next(task.schedule, now, task.name)
                self.next[task.name] = deadline
            if now >= deadline:
                due.append(task.name)
                self.next[task.name] = self._next(task.schedule, now, task.name)
        return due

    def _next(self, expression: str, moment: float, name: str) -> float:
        """Return the next fire time for one task."""
        return Schedule.parse(expression).next_after(moment, jitter_s=self.jitter_s, name=name)

    def tick(self, moment: float | None = None) -> list[str]:
        """Run all due tasks and return their run ids."""
        return [self.service.run(name) for name in self.due(moment)]

    async def serve(self, *, interval_s: float = 0.5, stop: asyncio.Event | None = None) -> None:
        """Run the scheduler loop without blocking the event loop."""
        while stop is None or not stop.is_set():
            await asyncio.to_thread(self.tick)
            await asyncio.sleep(interval_s)
