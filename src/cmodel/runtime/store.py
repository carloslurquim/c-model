"""SQLite persistence for tasks, runs, events, and key-value state."""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any

_SCHEMA_VERSION = 2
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
"""
_RECOVERY_STATES = ("ok", "error", "canceled", "skipped", "interrupted")


class Store:
    """Small WAL-mode SQLite store with explicit migrations."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        self.connection = sqlite3.connect(path, timeout=3.0, check_same_thread=False)
        os.chmod(path, 0o600)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(path) + suffix)
            if sidecar.exists():
                os.chmod(sidecar, 0o600)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA busy_timeout=3000")
        self.connection.executescript(_SCHEMA)
        row = self.connection.execute("SELECT version FROM schema_version").fetchone()
        if row is not None and int(row[0]) > _SCHEMA_VERSION:
            self.connection.close()
            raise RuntimeError(f"unsupported future store schema: {row[0]}")
        columns = {str(row[1]) for row in self.connection.execute("PRAGMA table_info(runs)")}
        additions = {
            "task_name": "TEXT",
            "script_hash": "TEXT",
            "state": "TEXT",
            "started_at": "INTEGER",
            "ended_at": "INTEGER",
            "exit_code": "INTEGER",
            "error_code": "TEXT",
            "metrics_json": "TEXT",
            "worker_pid": "INTEGER",
        }
        for name, kind in additions.items():
            if name not in columns:
                self.connection.execute(f"ALTER TABLE runs ADD COLUMN {name} {kind}")
        self.connection.execute("CREATE INDEX IF NOT EXISTS events_run_id ON events(run_id)")
        self.connection.execute("CREATE INDEX IF NOT EXISTS runs_task_name ON runs(task_name)")
        self.connection.execute("DELETE FROM schema_version")
        self.connection.execute(
            "INSERT INTO schema_version(version) VALUES (?)", (_SCHEMA_VERSION,)
        )
        self.connection.commit()
        os.chmod(path, 0o600)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(path) + suffix)
            if sidecar.exists():
                os.chmod(sidecar, 0o600)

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
            "INSERT INTO tasks(name, script_hash, schedule, enabled, created_at, last_run_at) "
            "VALUES (?, ?, ?, 1, ?, NULL) "
            "ON CONFLICT(name) DO UPDATE SET script_hash = excluded.script_hash, "
            "schedule = excluded.schedule",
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

    def start_run(
        self,
        run_id: str,
        task_name: str,
        script_hash: str,
        now: int,
        *,
        worker_pid: int | None = None,
    ) -> None:
        """Insert a new run in the running state."""
        self.execute(
            "INSERT INTO runs(id, task_name, script_hash, state, started_at, ended_at, "
            "exit_code, error_code, metrics_json, worker_pid) "
            "VALUES (?, ?, ?, 'running', ?, NULL, NULL, NULL, NULL, ?)",
            (run_id, task_name, script_hash, now, worker_pid),
        )

    def claim_run(
        self,
        run_id: str,
        task_name: str,
        script_hash: str,
        now: int,
        *,
        worker_pid: int | None = None,
    ) -> bool:
        """Atomically claim one run when no other run is active."""
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            active = self.connection.execute(
                "SELECT COUNT(*) FROM runs WHERE task_name = ? AND state = 'running'",
                (task_name,),
            ).fetchone()[0]
            if active:
                self.connection.rollback()
                return False
            self.connection.execute(
                "INSERT INTO runs(id, task_name, script_hash, state, started_at, ended_at, "
                "exit_code, error_code, metrics_json, worker_pid) "
                "VALUES (?, ?, ?, 'running', ?, NULL, NULL, NULL, NULL, ?)",
                (run_id, task_name, script_hash, now, worker_pid),
            )
            self.connection.commit()
            return True
        except Exception:
            self.connection.rollback()
            raise

    def recover_stale_runs(self, now: int) -> int:
        """Mark runs whose worker process is gone as interrupted."""
        rows = self.connection.execute(
            "SELECT id, worker_pid FROM runs WHERE state = 'running'"
        ).fetchall()
        recovered = 0
        for row in rows:
            pid = row["worker_pid"]
            alive = False
            if pid is not None:
                try:
                    os.kill(int(pid), 0)
                    alive = True
                except ProcessLookupError:
                    pass
                except PermissionError:
                    alive = True
            if not alive:
                self.finish_run(str(row["id"]), "interrupted", now)
                recovered += 1
        return recovered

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
        encoded = json.dumps(payload, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > 64 * 1024:
            encoded = json.dumps({"truncated": True}, separators=(",", ":"))
        self.execute(
            "INSERT INTO events(run_id, ts, kind, payload_json) VALUES (?, ?, ?, ?)",
            (run_id, int(time.time() * 1000), kind, encoded),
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
