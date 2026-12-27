"""Task, schedule, daemon, and service commands."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..._sandbox.policy import CapabilitySet
from ...app import RuntimeContext
from ...errors import CmError, CmlError
from ...runtime.scheduler import Scheduler
from ...runtime.store import Store
from ...runtime.tasks import TaskService
from .. import style
from ..output import emit_json


def _service(store: Store, context: RuntimeContext) -> TaskService:
    """Build a task service from the runtime context."""
    return TaskService(
        store,
        context.config,
        script_dir=context.paths.scripts_dir,
        state_db=context.paths.state_db,
    )


def _json_output(payload: dict[str, Any]) -> None:
    """Print the stable JSON envelope."""
    print(json.dumps(payload, separators=(",", ":")))


def _tasks(args: argparse.Namespace, context: RuntimeContext, store: Store) -> int:
    """Handle `cml tasks`."""
    service = _service(store, context)
    action = getattr(args, "action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    if action in {"list", "definitions"}:
        if action == "definitions":
            rows = [asdict(row) for row in service.list_tasks()]
        else:
            rows = store.query("SELECT * FROM runs ORDER BY started_at DESC, id")
        if as_json:
            emit_json("tasks", data=rows)
        else:
            for row in rows:
                style.console().print(style.info(json.dumps(row, separators=(",", ":"))))
        return 0
    if action in {"show", "logs", "cancel", "retry"}:
        identifier = str(args.id)
        if action == "show":
            rows = store.query("SELECT * FROM runs WHERE id = ?", (identifier,))
        elif action == "logs":
            rows = store.query("SELECT * FROM events WHERE run_id = ?", (identifier,))
        elif action == "cancel":
            if not store.query("SELECT 1 FROM runs WHERE id = ?", (identifier,)):
                raise CmError("CM-E501", f"unknown run: {identifier}")
            store.finish_run(identifier, "canceled", int(time.time()), error_code="canceled")
            rows = store.query("SELECT * FROM runs WHERE id = ?", (identifier,))
        else:
            original = store.query("SELECT * FROM runs WHERE id = ?", (identifier,))
            if not original:
                raise CmError("CM-E501", f"unknown run: {identifier}")
            rows = original
            run_id = service.run(str(original[0]["task_name"]))
            rows = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))
        if not rows:
            raise CmError("CM-E501", f"unknown run: {identifier}")
        if as_json:
            emit_json("tasks", data=rows)
        else:
            for row in rows:
                print(json.dumps(row, separators=(",", ":")))
        return 0
    raise CmError("CM-E501", f"unknown task action: {action}")


def _schedule(args: argparse.Namespace, context: RuntimeContext, store: Store) -> int:
    """Handle `cml schedule`."""
    service = _service(store, context)
    action = getattr(args, "action", None) or "list"
    if action == "list":
        rows = [asdict(row) for row in service.list_tasks()]
        if getattr(args, "json", False):
            emit_json("schedule", data=rows)
        else:
            for row in rows:
                style.console().print(
                    style.info(f"{row['name']}\t{row['schedule']}\t{row['enabled']}")
                )
        return 0
    if action == "add":
        path = Path(args.path)
        if path.suffix != ".py":
            raise CmError(
                "CM-E708",
                "scheduled units must be .py; legacy CM was archived outside public releases",
            )
        schedule = f'every("{args.every}")' if args.every else f'cron("{args.cron}")'
        from ...runtime.schedule import Schedule

        Schedule.parse(schedule)
        name = path.stem
        service.register(name, path, schedule, CapabilitySet())
        style.print_ok(f"registered: {name}")
        return 0
    if action in {"remove", "enable", "disable"}:
        name = str(args.name)
        changed = (
            store.remove_task(name)
            if action == "remove"
            else store.set_task_enabled(name, action == "enable")
        )
        if not changed:
            raise CmError("CM-E501", f"unknown task: {name}")
        style.print_ok(f"{action}: {name}")
        return 0
    raise CmError("CM-E501", f"unknown schedule action: {action}")


def _daemon(args: argparse.Namespace, context: RuntimeContext, store: Store) -> int:
    """Run the foreground scheduler loop."""
    service = _service(store, context)
    scheduler = Scheduler(store, service)
    if getattr(args, "detach", False):
        child_pid = os.fork()
        if child_pid > 0:
            print(child_pid)
            return 0
    try:
        asyncio.run(scheduler.serve())
    except KeyboardInterrupt:
        return 130
    return 0


def _unit_text(context: RuntimeContext) -> str:
    """Render the experimental user systemd unit."""
    executable = Path(sys.argv[0]).resolve().as_posix()
    return (
        "[Unit]\nDescription=C-Model scheduler\n[Service]\nType=simple\n"
        f"WorkingDirectory={Path.cwd().resolve().as_posix()}\n"
        f"ExecStart={executable} daemon\n"
        "[Install]\nWantedBy=default.target\n"
    )


def _unit_path() -> Path:
    """Return the user systemd unit path."""
    return Path.home() / ".config" / "systemd" / "user" / "cmodel.service"


def _systemctl(action: str) -> None:
    """Run one user systemctl command when systemctl is available."""
    try:
        subprocess.run(["systemctl", "--user", action, "cmodel.service"], check=False)
    except FileNotFoundError:
        sys.stderr.write(f"cml: systemctl unavailable; skipped --user {action}\n")


def _daemon_reload() -> None:
    """Reload the user systemd manager when systemctl is available."""
    try:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    except FileNotFoundError:
        sys.stderr.write("cml: systemctl unavailable; skipped --user daemon-reload\n")


def _service_command(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Generate, install, enable, start, or remove the experimental user service."""
    if not context.config.experiments.jobs:
        raise CmlError("CML-E010", "service is experimental; set [experiments] jobs = true")
    unit = _unit_path()
    action = getattr(args, "action", None)
    if action == "generate":
        print(_unit_text(context), end="")
        return 0
    if action == "install":
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(_unit_text(context), encoding="utf-8")
        _daemon_reload()
        print(unit)
        return 0
    if action == "enable":
        _systemctl("enable")
        print(f"enabled: {unit}")
        return 0
    if action == "start":
        _systemctl("start")
        print(f"started: {unit}")
        return 0
    if action == "uninstall":
        unit.unlink(missing_ok=True)
        _daemon_reload()
        print(unit)
        return 0
    raise CmError("CM-E501", f"unknown service action: {action}")


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Dispatch task management commands."""
    if args.command == "service":
        return _service_command(args, context)
    store = Store(context.paths.state_db)
    try:
        if args.command == "tasks":
            return _tasks(args, context, store)
        if args.command == "schedule":
            return _schedule(args, context, store)
        return _daemon(args, context, store)
    finally:
        store.close()
