"""JSON file logging with optional pretty stderr output."""

from __future__ import annotations

import json
import logging
import logging.handlers
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class JsonFormatter(logging.Formatter):
    """Format log records as flat JSON lines."""

    def format(self, record: logging.LogRecord) -> str:
        """Return a JSON line for one log record."""
        payload: dict[str, Any] = {
            "ts": int(record.created * 1000),
            "level": record.levelname,
            "event": getattr(record, "event", record.getMessage()),
            "run_id": getattr(record, "run_id", None),
            "code": getattr(record, "code", None),
        }
        fields = getattr(record, "fields", {})
        if isinstance(fields, dict):
            payload.update(fields)
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def configure_logging(log_file: Path, *, debug: bool = False) -> logging.Logger:
    """Configure the cml logger with a rotating JSON file handler."""
    logger = logging.getLogger("cml")
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    logger.handlers.clear()
    logger.propagate = False
    handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=1_048_576, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    if sys.stderr.isatty():
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(stream)
    return logger


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    run_id: str | None = None,
    code: str | None = None,
    **fields: Any,
) -> None:
    """Log one structured event."""
    logger.info(
        "",
        extra={"event": event, "run_id": run_id, "code": code, "fields": fields},
    )


def utc_now() -> str:
    """Return the current UTC time in ISO 8601 form."""
    return datetime.now(UTC).isoformat()
