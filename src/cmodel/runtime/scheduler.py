"""Five-field cron and interval scheduler with an injectable clock."""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from ..errors import CmError
from .store import Store
from .tasks import TaskService

_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_WEEKDAYS = {
    "sun": 0,
    "mon": 1,
    "tue": 2,
    "wed": 3,
    "thu": 4,
    "fri": 5,
    "sat": 6,
}


def _number(token: str, names: dict[str, int]) -> int:
    """Parse one numeric or named cron token."""
    if token.lower() in names:
        return names[token.lower()]
    return int(token)


def _field(value: str, low: int, high: int, names: dict[str, int] | None = None) -> frozenset[int]:
    """Parse one cron field into a set of allowed values."""
    names = names or {}
    result: set[int] = set()
    for part in value.split(","):
        base, separator, step_text = part.partition("/")
        step = int(step_text) if separator else 1
        if step < 1:
            raise ValueError("cron step must be positive")
        if base == "*":
            start, end = low, high
        elif "-" in base:
            first, last = base.split("-", 1)
            start, end = _number(first, names), _number(last, names)
        else:
            start = end = _number(base, names)
        if not low <= start <= end <= high:
            raise ValueError(f"cron field out of range: {value}")
        result.update(range(start, end + 1, step))
    if not result:
        raise ValueError(f"empty cron field: {value}")
    return frozenset(result)


def jitter_for(name: str, base: float, jitter_s: float) -> float:
    """Return deterministic jitter derived from the task name and fire time."""
    if jitter_s <= 0:
        return 0.0
    digest = hashlib.sha256(f"{name}:{int(base)}".encode()).digest()
    span = int.from_bytes(digest[:4], "big")
    return float((span % (int(jitter_s) * 2 + 1)) - int(jitter_s))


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
            raise CmError("CM-E201", "invalid schedule expression")
        return cls(match.group(1), match.group(2))

    def next_after(self, moment: float, *, jitter_s: float = 30.0, name: str = "") -> float:
        """Return the next fire time after `moment`."""
        if self.kind == "every":
            match = re.fullmatch(r"(\d+)([smhd])", self.value)
            if match is None:
                raise CmError("CM-E201", f"invalid every expression: {self.value}")
            multiplier = {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]
            interval = max(60, int(match.group(1)) * multiplier)
            base = moment + interval
        else:
            try:
                fields = self.value.split()
                if len(fields) != 5:
                    raise ValueError("cron requires five fields")
                minutes = _field(fields[0], 0, 59)
                hours = _field(fields[1], 0, 23)
                days = _field(fields[2], 1, 31)
                months = _field(fields[3], 1, 12, _MONTHS)
                weekdays = _field(fields[4], 0, 7, _WEEKDAYS)
                weekdays = frozenset(0 if value == 7 else value for value in weekdays)
            except ValueError as exc:
                raise CmError(
                    "CM-E201", f"invalid cron expression: {self.value}", note=str(exc)
                ) from exc
            start = datetime.fromtimestamp(moment, tz=UTC).replace(
                second=0, microsecond=0
            ) + timedelta(minutes=1)
            base = moment
            for offset in range(60 * 24 * 366):
                candidate = start + timedelta(minutes=offset)
                day_match = candidate.day in days
                weekday_match = (candidate.weekday() + 1) % 7 in weekdays
                if fields[2] == "*" or fields[4] == "*":
                    day_match = day_match and weekday_match
                else:
                    day_match = day_match or weekday_match
                if (
                    candidate.minute in minutes
                    and candidate.hour in hours
                    and candidate.month in months
                    and day_match
                ):
                    base = candidate.timestamp()
                    break
            else:
                raise CmError("CM-E201", f"cron expression never fires: {self.value}")
        return base + jitter_for(name, base, jitter_s)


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

    async def serve(self, *, interval_s: float = 0.5, stop: Any = None) -> None:
        """Run the scheduler loop without blocking the event loop."""
        while stop is None or not stop.is_set():
            await asyncio.to_thread(self.tick)
            await asyncio.sleep(interval_s)
