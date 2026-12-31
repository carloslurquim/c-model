from __future__ import annotations

import os
from pathlib import Path

import pytest

from cmodel._sandbox.policy import CapabilitySet
from cmodel.runtime.store import Store
from cmodel.runtime.tasks import TaskService
from tests.support import SCRIPT, claim_once, task_config


def test_store_schema_and_retention(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.start_run("old", "task", "hash", 1)
    store.finish_run("old", "ok", 2)
    for index in range(10):
        store.add_event("old", "log", {"i": index})
    assert len(store.query("SELECT * FROM events WHERE run_id = 'old'")) == 10
    assert store.prune(older_than_days=1, now=2_592_002) == 11
    assert store.query("SELECT * FROM runs") == []


def test_register_task_preserves_lifecycle_metadata(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.register_task("backup", "old-hash", 'every("1m")', 100)
    store.set_task_enabled("backup", False)
    store.execute("UPDATE tasks SET last_run_at = 555 WHERE name = 'backup'")

    store.register_task("backup", "new-hash", 'every("2m")', 200)

    row = store.query("SELECT * FROM tasks WHERE name = 'backup'")[0]
    assert row["script_hash"] == "new-hash"
    assert row["schedule"] == 'every("2m")'
    assert row["enabled"] == 0
    assert row["created_at"] == 100
    assert row["last_run_at"] == 555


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


def test_overlapping_run_is_skipped_and_recorded(tmp_path: Path) -> None:
    script = tmp_path / "overlap.py"
    script.write_text(SCRIPT, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    service = TaskService(store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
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
            target=claim_once,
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
    service = TaskService(store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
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
    service = TaskService(store, task_config(), script_dir=tmp_path, state_db=tmp_path / "state.db")
    service.register("missing", script, 'every("1m")', CapabilitySet.from_mapping({"store": True}))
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
