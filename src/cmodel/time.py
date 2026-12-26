"""Small standard-library time helpers."""

import time
from datetime import UTC, datetime


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def sleep_ms(ms: int) -> None:
    time.sleep(ms / 1000)
