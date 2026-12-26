"""Task, schedule, daemon, and service commands."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ...app import RuntimeContext
from ...dsl import ast
from ...dsl.parser import parse
from ...errors import CmError, CmlError
from ...runtime.scheduler import Scheduler
from ...runtime.store import Store
from ...runtime.tasks import TaskService
from ...sandbox.policy import CapabilitySet
from .. import style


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
    if action == "list":
        rows = [asdict(row) for row in service.list_tasks()]
        if getattr(args, "json", False):
            _json_output(
                {"ok": True, "command": "tasks", "data": rows, "error": None, "metrics": {}}
            )
        else:
            for row in rows:
                style.console().print(
                    style.info(f"{row['name']}\t{row['schedule']}\t{row['enabled']}")
                )
        return 0
    if action in {"show", "logs", "cancel", "retry"}:
        identifier = str(args.id)
        if action == "show":
            rows = store.query("SELECT * FROM runs WHERE id = ?", (identifier,))
        elif action == "logs":
            rows = store.query("SELECT * FROM events WHERE run_id = ?", (identifier,))
        elif action == "cancel":
            store.finish_run(identifier, "canceled", int(time.time()), error_code="canceled")
            rows = store.query("SELECT * FROM runs WHERE id = ?", (identifier,))
        else:
            original = store.query("SELECT * FROM runs WHERE id = ?", (identifier,))
            if not original:
                raise CmError("CM-E501", f"unknown run: {identifier}")
            rows = original
            run_id = service.run(str(original[0]["task_name"]))
            rows = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))
        if getattr(args, "json", False):
            _json_output(
                {"ok": True, "command": "tasks", "data": rows, "error": None, "metrics": {}}
            )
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
        for row in rows:
            print(f"{row['name']}\t{row['schedule']}\t{row['enabled']}")
        return 0
    if action == "add":
        path = Path(args.path)
        source = path.read_text(encoding="utf-8")
        program = parse(source, str(path))
        declaration = next(
            (item for item in program.items if isinstance(item, ast.ScheduleDecl)), None
        )
        if declaration is None:
            raise CmError("CM-E501", "script has no schedule")
        name = str(declaration.name)
        schedule = f'{declaration.schedule.kind}("{declaration.schedule.value}")'
        policy = CapabilitySet.from_mapping(program.pragmas[0].args if program.pragmas else {})
        service.register(name, path, schedule, policy)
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
        print(f"{action}: {name}")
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


def _service_command(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Install or remove the user systemd unit on explicit request."""
    if not context.config.experiments.jobs:
        raise CmlError("CML-E010", "service is experimental; set [experiments] jobs = true")
    unit = context.paths.config_dir / "cml.service"
    action = getattr(args, "action", None)
    if action == "install":
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(
            "[Unit]\nDescription=C-Model scheduler\n[Service]\nType=simple\n"
            "ExecStart=" + Path(sys.argv[0]).resolve().as_posix() + " daemon\n"
            "[Install]\nWantedBy=default.target\n",
            encoding="utf-8",
        )
        print(unit)
        return 0
    if action == "uninstall":
        unit.unlink(missing_ok=True)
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
