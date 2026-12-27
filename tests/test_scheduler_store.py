"""SQLite store, schedule firing, overlap skip, and daemon behavior."""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from argparse import Namespace
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cmodel._sandbox.policy import CapabilitySet
from cmodel.app import RuntimeContext
from cmodel.cli.commands import tasks as task_commands
from cmodel.config import (
    ApiConfig,
    Config,
    CoreConfig,
    ExperimentsConfig,
    LimitsConfig,
    OllamaConfig,
    PathConfig,
    SandboxConfig,
)
from cmodel.errors import CmError
from cmodel.paths import resolve_paths
from cmodel.runtime.schedule import Schedule, jitter_for
from cmodel.runtime.scheduler import Scheduler
from cmodel.runtime.store import Store
from cmodel.runtime.tasks import TaskService

from .conftest import run_cml

SCRIPT = (
    "from cmodel import cap, store\n\n@cap(store=True)\ndef main():\n"
    '    store.set("last", "1")\n\nmain()\n'
)


def _claim_once(path: Path, run_id: str, start: Any, results: Any) -> None:
    """Claim one run from an independent child process."""
    store = Store(path)
    start.wait()
    results.put(store.claim_run(run_id, "backup", "hash", 1000, worker_pid=os.getpid()))
    store.close()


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


def test_store_rejects_future_schema_and_bounds_events(tmp_path: Path) -> None:
    import sqlite3

    path = tmp_path / "future.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
    connection.execute("INSERT INTO schema_version VALUES (999)")
    connection.commit()
    connection.close()
    with pytest.raises(RuntimeError, match="future store schema"):
        Store(path)
    store = Store(tmp_path / "events.db")
    store.add_event("run", "log", {"payload": "x" * 100_000})
    row = store.query("SELECT payload_json FROM events")[0]
    assert len(row["payload_json"].encode()) <= 64 * 1024


def test_store_migrates_schema_one(tmp_path: Path) -> None:
    import sqlite3
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
    connection.execute("INSERT INTO schema_version VALUES (1)")
    connection.execute("CREATE TABLE runs (id TEXT PRIMARY KEY)")
    connection.commit()
    connection.close()
    store = Store(path)
    columns = {row[1] for row in store.connection.execute("PRAGMA table_info(runs)")}
    assert "worker_pid" in columns
    assert store.query("SELECT version FROM schema_version") == [{"version": 2}]


def test_schedules_compute_next_fire_time() -> None:
    schedule = Schedule.parse('every("1m")')
    assert schedule.kind == "every"
    assert schedule.next_after(1000, jitter_s=0) == 1060
    cron = Schedule.parse('cron("0 8 * * *")')
    assert cron.next_after(1000, jitter_s=0) == 28800


def test_cron_accepts_fields_and_rejects_invalid_expressions() -> None:
    assert Schedule.parse('cron("*/15 9-17 1,15 jan mon-fri")').next_after(1000, jitter_s=0) > 1000
    with pytest.raises(CmError) as raised:
        Schedule.parse('cron("0 8 * *")').next_after(1000)
    assert raised.value.code == "CM-E201"
    with pytest.raises(CmError) as raised:
        Schedule.parse('cron("60 8 * * *")').next_after(1000)
    assert raised.value.code == "CM-E201"


def test_jitter_is_deterministic_per_task_and_timestamp() -> None:
    base = 1_700_000_000.0
    assert jitter_for("backup", base, 30) == jitter_for("backup", base, 30)
    assert -30 <= jitter_for("backup", base, 30) <= 30
    assert jitter_for("alpha", base, 30) != jitter_for("beta", base, 30)
    first = Schedule.parse('every("1m")').next_after(base, jitter_s=30, name="backup")
    second = Schedule.parse('every("1m")').next_after(base, jitter_s=30, name="backup")
    assert first == second


def test_cron_leap_day_and_interval_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime

    leap = Schedule.parse('cron("0 8 29 2 *")').next_after(1_735_689_600, jitter_s=0)
    assert datetime.fromtimestamp(leap, tz=UTC).date() == datetime(2028, 2, 29, tzinfo=UTC).date()
    assert datetime.fromtimestamp(leap, tz=UTC).hour == 8
    with pytest.raises(CmError) as short:
        Schedule.parse('every("10s")')
    assert short.value.code == "CM-E201"

    previous = os.environ.get("TZ")
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        assert Schedule.parse('cron("0 8 29 2 *")').next_after(1_735_689_600, jitter_s=0) == leap
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()


def test_registered_script_runs_from_another_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cmodel._sandbox.landlock import probe_rules

    source_dir = tmp_path / "source"
    other_dir = tmp_path / "elsewhere"
    source_dir.mkdir()
    other_dir.mkdir()
    script = source_dir / "script.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=source_dir, state_db=tmp_path / "state.db")
    service.register("remote", script, 'every("1m")', CapabilitySet())
    row = store.query("SELECT path FROM scripts")[0]
    assert Path(str(row["path"])).is_absolute()
    monkeypatch.chdir(other_dir)
    run_id = service.run("remote")
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))[0]
    expected = "ok" if probe_rules().get("status") == "active" else "error"
    assert run["state"] == expected
    assert run["error_code"] != "CM-E501"


def test_systemd_unit_installs_in_user_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(
        task_commands.subprocess,
        "run",
        lambda argv, **kwargs: calls.append(argv) or SimpleNamespace(returncode=0),
    )
    settings = replace(config(), experiments=replace(config().experiments, jobs=True))
    context = RuntimeContext(settings, resolve_paths(os.environ))
    args = Namespace(command="service", action="install")
    assert task_commands.run(args, context) == 0
    unit = tmp_path / ".config" / "systemd" / "user" / "cmodel.service"
    content = unit.read_text(encoding="utf-8")
    assert f"WorkingDirectory={Path.cwd().resolve().as_posix()}" in content
    assert "ExecStart=" in content and " daemon" in content
    assert calls == [["systemctl", "--user", "daemon-reload"]]


def test_systemd_lifecycle_separates_operations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(
        task_commands.subprocess,
        "run",
        lambda argv, **kwargs: calls.append(argv) or SimpleNamespace(returncode=0),
    )
    settings = replace(config(), experiments=replace(config().experiments, jobs=True))
    context = RuntimeContext(settings, resolve_paths(os.environ))
    for action in ("generate", "install", "enable", "start", "uninstall"):
        assert task_commands.run(Namespace(command="service", action=action), context) == 0
    unit = tmp_path / ".config" / "systemd" / "user" / "cmodel.service"
    assert not unit.exists()
    assert calls.count(["systemctl", "--user", "daemon-reload"]) == 2
    assert ["systemctl", "--user", "enable", "cmodel.service"] in calls
    assert ["systemctl", "--user", "start", "cmodel.service"] in calls


def test_scheduler_fires_and_persists_runs(tmp_path: Path) -> None:
    script = tmp_path / "scheduled.py"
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
    from cmodel._sandbox.landlock import probe_rules

    expected = "ok" if probe_rules().get("status") == "active" else "error"
    assert run["state"] == expected
    events = store.query("SELECT * FROM events WHERE run_id = ?", (run_ids[0],))
    assert {row["kind"] for row in events} >= {"start", expected}


def test_task_policy_round_trip_excludes_audit_metadata(tmp_path: Path) -> None:
    script = tmp_path / "task.py"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("backup", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
    restored = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    policy = next(iter(restored.policies.values()))
    assert "script_hash" not in policy
    assert policy["store"] is True


def test_overlapping_run_is_skipped_and_recorded(tmp_path: Path) -> None:
    script = tmp_path / "overlap.py"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("overlap", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
    store.start_run("active", "overlap", "hash", 1000, worker_pid=os.getpid())
    run_id = service.run("overlap")
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))[0]
    assert run["state"] == "skipped"
    events = store.query("SELECT * FROM events WHERE run_id = ?", (run_id,))
    assert any(row["kind"] == "skip" and "overlap" in row["payload_json"] for row in events)


def test_two_processes_claim_one_run(tmp_path: Path) -> None:
    from multiprocessing import get_context

    store_path = tmp_path / "state.db"
    Store(store_path).close()
    context = get_context("spawn")
    start = context.Event()
    results = context.Queue()
    processes = [
        context.Process(
            target=_claim_once,
            args=(store_path, f"claim-{index}", start, results),
        )
        for index in range(2)
    ]
    for process in processes:
        process.start()
    start.set()
    claims = sorted(results.get(timeout=5) for _ in processes)
    for process in processes:
        process.join(timeout=5)
    assert claims == [False, True]


def test_changed_script_is_refused_before_execution(tmp_path: Path) -> None:
    script = tmp_path / "integrity.py"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.clock = lambda: 1000.0
    service.register(
        "integrity", script, 'every("1m")', CapabilitySet.from_mapping({"store": True})
    )
    script.write_text(SCRIPT + "\n// changed\n", encoding="utf-8")
    run_id = service.run("integrity")
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))[0]
    assert run["state"] == "error"
    assert run["error_code"] == "CM-E705"


def test_missing_registered_script_finishes_run_as_error(tmp_path: Path) -> None:
    script = tmp_path / "missing.py"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register(
        "missing", script, 'every("1m")', CapabilitySet.from_mapping({"store": True})
    )
    script.unlink()
    run_id = service.run("missing")
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))[0]
    assert run["state"] == "error"
    assert run["error_code"] == "CM-E501"
    events = store.query("SELECT * FROM events WHERE run_id = ?", (run_id,))
    assert any(row["kind"] == "error" for row in events)


def test_stale_running_rows_are_recovered(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.start_run("stale", "backup", "hash", 1000, worker_pid=999999)
    assert store.recover_stale_runs(1001) == 1
    run = store.query("SELECT * FROM runs WHERE id = 'stale'")[0]
    assert run["state"] == "interrupted"


def test_scheduler_does_not_block_unrelated_coroutines(tmp_path: Path) -> None:
    blocked = threading.Event()

    class BlockingService:
        def list_tasks(self) -> list[Any]:
            return [SimpleNamespace(name="slow", enabled=True, schedule='every("1m")')]

        def run(self, name: str) -> str:
            blocked.wait(0.05)
            return "run"

    scheduler = Scheduler(Store(tmp_path / "state.db"), BlockingService(), jitter_s=0)
    ticks: list[int] = []

    async def unrelated() -> None:
        for _ in range(3):
            await asyncio.sleep(0.01)
            ticks.append(len(ticks))

    async def scenario() -> None:
        await asyncio.gather(
            asyncio.to_thread(scheduler.tick),
            unrelated(),
        )

    asyncio.run(scenario())
    assert len(ticks) == 3


def test_daemon_loop_runs_until_stop(tmp_path: Path) -> None:
    script = tmp_path / "daemon.py"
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
    script = tmp_path / "cli.py"
    script.write_text(SCRIPT, encoding="utf-8")
    added = run_cml(config_path, env, "schedule", "add", str(script), "--every", "1m", timeout=15)
    assert added.returncode == 0, added.stderr
    listed = run_cml(config_path, env, "schedule", "list", timeout=15)
    assert "cli" in listed.stdout
    definitions = run_cml(config_path, env, "tasks", "definitions", "--json", timeout=15)
    assert json.loads(definitions.stdout)["data"]
    runs = run_cml(config_path, env, "tasks", "list", "--json", timeout=15)
    assert json.loads(runs.stdout)["data"] == []
