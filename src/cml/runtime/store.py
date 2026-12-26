"""SQLite persistence for tasks, runs, events, and key-value state."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

_SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS kv (
  key TEXT PRIMARY KEY, value TEXT, updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS scripts (
  hash TEXT PRIMARY KEY, path TEXT, mtime INTEGER, caps_json TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
  name TEXT PRIMARY KEY, script_hash TEXT, schedule TEXT, enabled INTEGER,
  created_at INTEGER, last_run_at INTEGER
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, task_name TEXT, script_hash TEXT, state TEXT,
  started_at INTEGER, ended_at INTEGER, exit_code INTEGER,
  error_code TEXT, metrics_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, ts INTEGER,
  kind TEXT, payload_json TEXT
);
CREATE INDEX IF NOT EXISTS events_run_id ON events(run_id);
CREATE INDEX IF NOT EXISTS runs_task_name ON runs(task_name);
"""


class Store:
    """Small WAL-mode SQLite store with explicit migrations."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=3.0)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA busy_timeout=3000")
        self.connection.executescript(_SCHEMA)
        self.connection.execute(
            "INSERT OR IGNORE INTO schema_version(version) VALUES (?)", (_SCHEMA_VERSION,)
        )
        self.connection.commit()

    def close(self) -> None:
        """Close the underlying connection."""
        self.connection.close()

    def execute(self, sql: str, parameters: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        """Execute one statement and commit."""
        cursor = self.connection.execute(sql, parameters)
        self.connection.commit()
        return cursor

    def query(self, sql: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        """Return rows as dictionaries."""
        return [dict(row) for row in self.connection.execute(sql, parameters).fetchall()]

    def register_task(self, name: str, script_hash: str, schedule: str, now: int) -> None:
        """Register or update one scheduled task."""
        self.execute(
            "INSERT OR REPLACE INTO tasks(name, script_hash, schedule, enabled, "
            "created_at, last_run_at) "
            "VALUES (?, ?, ?, 1, ?, NULL)",
            (name, script_hash, schedule, now),
        )

    def register_script(self, script_hash: str, path: Path, mtime: int, caps_json: str) -> None:
        """Persist the script hash to path mapping."""
        self.execute(
            "INSERT OR REPLACE INTO scripts(hash, path, mtime, caps_json) VALUES (?, ?, ?, ?)",
            (script_hash, str(path), mtime, caps_json),
        )

    def set_task_enabled(self, name: str, enabled: bool) -> bool:
        """Enable or disable a task by name."""
        cursor = self.execute("UPDATE tasks SET enabled = ? WHERE name = ?", (int(enabled), name))
        return cursor.rowcount > 0

    def remove_task(self, name: str) -> bool:
        """Remove a task by name."""
        cursor = self.execute("DELETE FROM tasks WHERE name = ?", (name,))
        return cursor.rowcount > 0

    def start_run(self, run_id: str, task_name: str, script_hash: str, now: int) -> None:
        """Insert a new run in the running state."""
        self.execute(
            "INSERT INTO runs(id, task_name, script_hash, state, started_at, ended_at, "
            "exit_code, error_code, metrics_json) "
            "VALUES (?, ?, ?, 'running', ?, NULL, NULL, NULL, NULL)",
            (run_id, task_name, script_hash, now),
        )

    def finish_run(
        self,
        run_id: str,
        state: str,
        now: int,
        *,
        exit_code: int | None = None,
        error_code: str | None = None,
        metrics_json: str | None = None,
    ) -> None:
        """Finish one run with its outcome."""
        self.execute(
            "UPDATE runs SET state = ?, ended_at = ?, exit_code = ?, error_code = ?, "
            "metrics_json = ? WHERE id = ?",
            (state, now, exit_code, error_code, metrics_json, run_id),
        )

    def add_event(self, run_id: str, kind: str, payload: dict[str, Any]) -> None:
        """Append one bounded event for a run."""
        import json

        count = self.query("SELECT COUNT(*) AS count FROM events WHERE run_id = ?", (run_id,))[0][
            "count"
        ]
        if count >= 2000:
            self.execute(
                "DELETE FROM events WHERE id = (SELECT MIN(id) FROM events WHERE run_id = ?)",
                (run_id,),
            )
        self.execute(
            "INSERT INTO events(run_id, ts, kind, payload_json) VALUES (?, ?, ?, ?)",
            (run_id, int(time.time() * 1000), kind, json.dumps(payload, separators=(",", ":"))),
        )

    def prune(self, *, older_than_days: int = 30, now: int | None = None) -> int:
        """Prune runs and events older than the retention window."""
        cutoff = (now if now is not None else int(time.time())) - older_than_days * 86400
        cursor = self.execute(
            "DELETE FROM events WHERE run_id IN (SELECT id FROM runs WHERE started_at < ?)",
            (cutoff,),
        )
        events = cursor.rowcount
        runs = self.execute("DELETE FROM runs WHERE started_at < ?", (cutoff,)).rowcount
        return events + runs
