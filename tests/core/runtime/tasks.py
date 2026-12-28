from __future__ import annotations

from pathlib import Path

import pytest

from cmodel._sandbox.policy import CapabilitySet
from cmodel.runtime.store import Store
from cmodel.runtime.tasks import TaskService
from tests.support import task_config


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
    service = TaskService(
        store, task_config(), script_dir=source_dir, state_db=tmp_path / "state.db"
    )
    service.register("remote", script, 'every("1m")', CapabilitySet())
    row = store.query("SELECT path FROM scripts")[0]
    assert Path(str(row["path"])).is_absolute()
    monkeypatch.chdir(other_dir)
    run_id = service.run("remote")
    run = store.query("SELECT * FROM runs WHERE id = ?", (run_id,))[0]
    expected = "ok" if probe_rules().get("status") == "active" else "error"
    assert run["state"] == expected
    assert run["error_code"] != "CM-E501"
