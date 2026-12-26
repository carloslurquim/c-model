"""Namespaced sqlite key-value builtins."""

from __future__ import annotations

import sqlite3
from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_capability
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one store builtin."""
    authorize_capability(context.policy, "store")
    key = f"{context.script_hash}:{args[0]}"
    with sqlite3.connect(context.state_db, timeout=3.0) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT, updated_at INTEGER)"
        )
        if name == "get":
            row = connection.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
            return row[0] if row else None
        if name == "set":
            connection.execute(
                "INSERT OR REPLACE INTO kv(key, value, updated_at) VALUES (?, ?, ?)",
                (key, str(args[1]), int(context.clock() * 1000)),
            )
            return True
        if name == "delete":
            connection.execute("DELETE FROM kv WHERE key = ?", (key,))
            return True
    raise CmError("CM-E504", f"unknown store builtin: {name}")
