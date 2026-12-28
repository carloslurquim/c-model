from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cmodel._sandbox.policy import CapabilitySet
from cmodel.errors import CmError
from cmodel.runtime.schedule import Schedule, jitter_for
from cmodel.runtime.scheduler import Scheduler
from cmodel.runtime.store import Store
from cmodel.runtime.tasks import TaskService
from tests.support import SCRIPT, run_cml, task_config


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


def test_scheduler_fires_and_persists_runs(tmp_path: Path) -> None:
    script = tmp_path / "scheduled.py"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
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
    service = TaskService(store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("backup", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
    restored = TaskService(
        store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db"
    )
    policy = next(iter(restored.policies.values()))
    assert "script_hash" not in policy
    assert policy["store"] is True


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
    service = TaskService(store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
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
