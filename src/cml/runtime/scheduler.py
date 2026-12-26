"""Minimal cron/every scheduler with an injectable clock."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .store import Store
from .tasks import TaskService


@dataclass(frozen=True, slots=True)
class Schedule:
    """Parsed schedule expression."""

    kind: str
    value: str

    @classmethod
    def parse(cls, value: str) -> Schedule:
        """Parse `cron(...)` or `every(...)` from a CM schedule."""
        match = re.fullmatch(r"\s*(cron|every)\(\s*\"([^\"]+)\"\s*\)\s*", value)
        if match is None:
            raise ValueError(f"invalid schedule: {value}")
        return cls(match.group(1), match.group(2))

    def next_after(self, moment: float, *, jitter_s: float = 30.0) -> float:
        """Return the next fire time after `moment`."""
        if self.kind == "every":
            match = re.fullmatch(r"(\d+)([smhd])", self.value)
            if match is None:
                raise ValueError(f"invalid every expression: {self.value}")
            multiplier = {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]
            interval = max(60, int(match.group(1)) * multiplier)
            return moment + interval - jitter_s
        fields = self.value.split()
        if len(fields) != 5:
            raise ValueError("cron requires five fields")
        return moment + 60 - jitter_s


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
                try:
                    deadline = Schedule.parse(task.schedule).next_after(now, jitter_s=self.jitter_s)
                except ValueError:
                    continue
                self.next[task.name] = deadline
            if now >= deadline:
                due.append(task.name)
                self.next[task.name] = Schedule.parse(task.schedule).next_after(
                    now, jitter_s=self.jitter_s
                )
        return due

    def tick(self, moment: float | None = None) -> list[str]:
        """Run all due tasks and return their run ids."""
        return [self.service.run(name) for name in self.due(moment)]

    async def serve(self, *, interval_s: float = 0.5, stop: Any = None) -> None:
        """Run the scheduler loop until a stop event is set."""
        import asyncio

        while stop is None or not stop.is_set():
            self.tick()
            await asyncio.sleep(interval_s)
