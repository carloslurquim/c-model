"""SQLite store, schedule firing, overlap skip, and daemon behavior."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from cml.config import (
    ApiConfig,
    Config,
    CoreConfig,
    ExperimentsConfig,
    LimitsConfig,
    OllamaConfig,
    PathConfig,
    SandboxConfig,
)
from cml.runtime.scheduler import Schedule, Scheduler
from cml.runtime.store import Store
from cml.runtime.tasks import TaskService
from cml.sandbox.policy import CapabilitySet

from .conftest import run_cml

SCRIPT = '@cap(store=true)\nflow main {\n  store.set("last", "1")\n}\n'


def config() -> Config:
    """Build a minimal config for task tests."""
    return Config(
        core=CoreConfig(),
        ollama=OllamaConfig(),
        paths=PathConfig(),
        limits=LimitsConfig(),
        sandbox=SandboxConfig(),
        api=ApiConfig(),
        experiments=ExperimentsConfig(),
    )


def test_store_schema_and_retention(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.start_run("old", "task", "hash", 1)
    store.finish_run("old", "ok", 2)
    for index in range(10):
        store.add_event("old", "log", {"i": index})
    assert len(store.query("SELECT * FROM events WHERE run_id = 'old'")) == 10
    assert store.prune(older_than_days=1, now=2_592_002) == 11
    assert store.query("SELECT * FROM runs") == []


def test_schedules_compute_next_fire_time() -> None:
    schedule = Schedule.parse('every("1m")')
    assert schedule.kind == "every"
    assert schedule.next_after(1000, jitter_s=0) == 1060
    cron = Schedule.parse('cron("0 8 * * *")')
    assert cron.next_after(1000, jitter_s=0) == 1060


def test_scheduler_fires_and_persists_runs(tmp_path: Path) -> None:
    script = tmp_path / "scheduled.cm"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("backup", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
    clock = [1000.0]
    scheduler = Scheduler(store, service, clock=lambda: clock[0], jitter_s=0)
    assert scheduler.due() == []
    clock[0] = 1060.0
    run_ids = scheduler.tick()
    assert len(run_ids) == 1
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_ids[0],))[0]
    assert run["state"] == "ok"
    events = store.query("SELECT * FROM events WHERE run_id = ?", (run_ids[0],))
    assert {row["kind"] for row in events} >= {"start", "ok"}


def test_overlapping_run_is_skipped_and_recorded(tmp_path: Path) -> None:
    script = tmp_path / "overlap.cm"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("overlap", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
    store.start_run("active", "overlap", "hash", 1000)
    run_id = service.run("overlap")
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))[0]
    assert run["state"] == "skipped"
    events = store.query("SELECT * FROM events WHERE run_id = ?", (run_id,))
    assert any(row["kind"] == "skip" and "overlap" in row["payload_json"] for row in events)


def test_daemon_loop_runs_until_stop(tmp_path: Path) -> None:
    script = tmp_path / "daemon.cm"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("daemon", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
    scheduler = Scheduler(store, service, jitter_s=0)
    stop = asyncio.Event()
    scheduler.next["daemon"] = 0.0

    async def stopper() -> None:
        await asyncio.sleep(0.05)
        stop.set()

    async def scenario() -> None:
        await asyncio.gather(scheduler.serve(interval_s=0.01, stop=stop), stopper())

    asyncio.run(scenario())
    assert store.query("SELECT * FROM runs")


def test_schedule_and_tasks_commands(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "cli.cm"
    script.write_text(
        "@cap(store=true)\n"
        'schedule job = every("1m") -> main\n'
        "flow main {\n"
        '  store.set("x", "y")\n'
        "}\n",
        encoding="utf-8",
    )
    added = run_cml(config_path, env, "schedule", "add", str(script), timeout=15)
    assert added.returncode == 0, added.stderr
    listed = run_cml(config_path, env, "schedule", "list", timeout=15)
    assert "job" in listed.stdout
    tasks = run_cml(config_path, env, "tasks", "list", "--json", timeout=15)
    assert json.loads(tasks.stdout)["data"]
