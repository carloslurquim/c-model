"""Task and run state machine backed by the SQLite store."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .._sandbox.manifest import manifest
from .._sandbox.policy import CapabilitySet
from ..config import Config
from ..errors import CmError
from .protocol import ScriptRequest
from .schedule import Schedule
from .store import Store
from .supervisor import Supervisor

VALID_STATES = frozenset({"queued", "running", "ok", "error", "canceled", "skipped", "interrupted"})


@dataclass(frozen=True, slots=True)
class Task:
    """A registered scheduled task."""

    name: str
    script_hash: str
    schedule: str
    enabled: bool
    created_at: int
    last_run_at: int | None


class TaskService:
    """Persist and execute task runs through the supervisor."""

    def __init__(self, store: Store, config: Config, *, script_dir: Path, state_db: Path) -> None:
        self.store = store
        self.config = config
        self.script_dir = script_dir
        self.state_db = state_db
        self.scripts: dict[str, Path] = {}
        self.policies: dict[str, dict[str, Any]] = {}
        self.supervisor = Supervisor()
        self.clock = __import__("time").time
        store.recover_stale_runs(int(self.clock()))
        for row in store.query("SELECT hash, path FROM scripts"):
            self.scripts[str(row["hash"])] = Path(str(row["path"]))
        for row in store.query("SELECT hash, caps_json FROM scripts"):
            self.policies[str(row["hash"])] = json.loads(str(row["caps_json"]))

    def register(self, name: str, path: Path, schedule: str, policy: CapabilitySet) -> None:
        """Register a task from a script and its schedule."""
        resolved = path.expanduser().resolve(strict=True)
        if not resolved.is_file():
            raise CmError("CM-E501", f"scheduled script is not a file: {path}")
        data = resolved.read_bytes()
        policy = manifest(data.decode("utf-8"), resolved).union(policy)
        script_hash = hashlib.sha256(data).hexdigest()
        self.scripts[script_hash] = resolved
        self.policies[script_hash] = policy.declaration()
        self.store.register_script(
            script_hash, resolved, int(resolved.stat().st_mtime), json.dumps(policy.declaration())
        )
        self.store.register_task(name, script_hash, schedule, int(self.clock()))

    def list_tasks(self) -> list[Task]:
        """Return all registered tasks."""
        return [
            Task(
                name=str(row["name"]),
                script_hash=str(row["script_hash"]),
                schedule=str(row["schedule"]),
                enabled=bool(row["enabled"]),
                created_at=int(row["created_at"]),
                last_run_at=row["last_run_at"],
            )
            for row in self.store.query("SELECT * FROM tasks ORDER BY name")
        ]

    def run(self, name: str) -> str:
        """Run one task, skipping overlapping runs."""
        rows = self.store.query("SELECT * FROM tasks WHERE name = ?", (name,))
        if not rows:
            raise CmError("CM-E501", f"unknown task: {name}")
        row = rows[0]
        if not row["enabled"]:
            raise CmError("CM-E501", f"task disabled: {name}")
        run_id = uuid.uuid4().hex
        now = int(self.clock())
        try:
            Schedule.parse(str(row["schedule"]))
        except CmError:
            self.store.finish_run(run_id, "error", now, error_code="CM-E201")
            self.store.add_event(run_id, "error", {"code": "CM-E201"})
            self.store.execute(
                "UPDATE tasks SET last_run_at = ? WHERE name = ?", (now, name)
            )
            return run_id
        if not self.store.claim_run(
            run_id, name, str(row["script_hash"]), now, worker_pid=os.getpid()
        ):
            self.store.start_run(run_id, name, str(row["script_hash"]), now)
            self.store.finish_run(run_id, "skipped", now, error_code="overlap")
            self.store.add_event(run_id, "skip", {"reason": "overlap"})
            self.store.execute("UPDATE tasks SET last_run_at = ? WHERE name = ?", (now, name))
            return run_id
        self.store.add_event(run_id, "start", {"task": name})
        script_hash = str(row["script_hash"])
        stored = self.scripts.get(script_hash)
        if stored is None:
            self.store.finish_run(run_id, "error", int(self.clock()), error_code="CM-E501")
            self.store.add_event(run_id, "error", {"code": "CM-E501"})
            self.store.execute(
                "UPDATE tasks SET last_run_at = ? WHERE name = ?", (int(self.clock()), name)
            )
            return run_id
        if not stored.is_absolute():
            stored = (self.script_dir / stored).resolve()
        try:
            path = stored.resolve(strict=True)
        except OSError:
            path = None
        if path is None or not path.is_absolute() or path != stored or not path.is_file():
            self.store.finish_run(run_id, "error", int(self.clock()), error_code="CM-E501")
            self.store.add_event(run_id, "error", {"code": "CM-E501"})
            self.store.execute(
                "UPDATE tasks SET last_run_at = ? WHERE name = ?", (int(self.clock()), name)
            )
            return run_id
        self.scripts[script_hash] = path
        try:
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != script_hash:
                self.store.finish_run(run_id, "error", int(self.clock()), error_code="CM-E705")
                self.store.add_event(run_id, "error", {"code": "CM-E705"})
                self.store.execute(
                    "UPDATE tasks SET last_run_at = ? WHERE name = ?", (int(self.clock()), name)
                )
                return run_id
            request = ScriptRequest(
                id=run_id,
                operation="python.run",
                args=[str(path)],
                policy=CapabilitySet.from_mapping(self.policies.get(script_hash, {})),
                limits=self.config.limits,
                script_dir=str(path.parent),
                cwd=str(Path.cwd()),
                timeout_s=self.config.limits.max_wall_ms / 1000,
                landlock_mode=self.config.sandbox.landlock,
                config={"max_llm_calls": self.config.limits.max_llm_calls},
                strict_sandbox=True,
                state_db=str(self.state_db),
                script_hash=script_hash,
            )
            result = self.supervisor.submit(request)
        except Exception as exc:
            code = exc.code if isinstance(exc, CmError) else "CM-E501"
            self.store.finish_run(run_id, "error", int(self.clock()), error_code=code)
            self.store.add_event(run_id, "error", {"code": code})
            self.store.execute(
                "UPDATE tasks SET last_run_at = ? WHERE name = ?", (int(self.clock()), name)
            )
            return run_id
        state = "ok" if result.ok else "error"
        self.store.finish_run(
            run_id,
            state,
            int(self.clock()),
            exit_code=0 if result.ok else 1,
            error_code=(result.error or {}).get("code"),
            metrics_json=json.dumps(result.metrics),
        )
        self.store.add_event(run_id, state, {"error": result.error, "metrics": result.metrics})
        self.store.execute(
            "UPDATE tasks SET last_run_at = ? WHERE name = ?", (int(self.clock()), name)
        )
        return run_id
