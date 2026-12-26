"""Task and run state machine backed by the SQLite store."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import Config
from ..errors import CmError
from ..sandbox.policy import CapabilitySet
from .protocol import ScriptRequest
from .store import Store
from .supervisor import Supervisor

VALID_STATES = frozenset(
    {"queued", "running", "ok", "error", "canceled", "skipped", "interrupted"}
)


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

    def register(self, name: str, path: Path, schedule: str, policy: CapabilitySet) -> None:
        """Register a task from a script and its schedule."""
        data = path.read_bytes()
        script_hash = hashlib.sha256(data).hexdigest()
        self.scripts[script_hash] = path
        self.policies[script_hash] = policy.audit(script_hash)
        self.store.register_script(
            script_hash, path, int(path.stat().st_mtime), json.dumps(policy.audit(script_hash))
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
        path = self.scripts.get(script_hash)
        if path is None:
            self.store.finish_run(run_id, "error", int(self.clock()), error_code="CM-E501")
            self.store.add_event(run_id, "error", {"code": "CM-E501"})
            return run_id
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != script_hash:
            self.store.finish_run(run_id, "error", int(self.clock()), error_code="CM-E705")
            self.store.add_event(run_id, "error", {"code": "CM-E705"})
            return run_id
        source = data.decode("utf-8")
        from ..dsl.parser import parse
        from ..dsl.typesys import check

        program = parse(source, str(path))
        policy = CapabilitySet.from_mapping(program.pragmas[0].args if program.pragmas else {})
        check(program, policy)
        request = ScriptRequest(
            id=run_id,
            operation="cm.run",
            args=[source, None, {}],
            policy=policy,
            limits=self.config.limits,
            script_dir=str(path.parent),
            cwd=str(Path.cwd()),
            timeout_s=self.config.limits.max_wall_ms / 1000,
            landlock_mode=self.config.sandbox.landlock,
            config={"max_llm_calls": self.config.limits.max_llm_calls},
            strict_sandbox=self.config.sandbox.strict,
            state_db=str(self.state_db),
            script_hash=script_hash,
        )
        result = self.supervisor.submit(request)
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
