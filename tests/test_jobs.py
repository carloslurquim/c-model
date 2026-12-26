"""Experimental jobs API gating and supervised execution."""

from __future__ import annotations

from pathlib import Path

import pytest

from cmodel import cap, jobs
from cmodel._sandbox.landlock import probe_rules
from cmodel.errors import CmError, CmlError


def test_jobs_spawn_requires_exec_capability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    @cap(exec=False)
    def spawn() -> str:
        return jobs.spawn(tmp_path / "script.py")

    with pytest.raises(CmError) as denied:
        spawn()
    assert denied.value.code == "CM-E404"


def test_jobs_spawn_requires_experiment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    @cap(exec=True)
    def spawn() -> str:
        return jobs.spawn(tmp_path / "script.py")

    with pytest.raises(CmlError) as denied:
        spawn()
    assert denied.value.code == "CML-E010"


def test_jobs_spawn_uses_supervisor_with_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if probe_rules().get("status") != "active":
        pytest.skip("jobs.spawn requires active Landlock")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CML_EXPERIMENTS_JOBS", "true")
    script = tmp_path / "script.py"
    script.write_text("print('job-ok')\n", encoding="utf-8")

    @cap(exec=True)
    def spawn() -> str:
        return jobs.spawn(script)

    run_id = spawn()
    result = jobs.wait(run_id)
    assert result["state"] == "ok"
    assert "job-ok" in str(result["stdout"])
