"""Beta environment inspection is opt-in and reports no secrets."""

from __future__ import annotations

import json
from pathlib import Path

from cmodel.beta import inspect_environment

from tests.support import run_cml


def test_beta_snapshot_is_machine_readable(tmp_path: Path) -> None:
    snapshot = inspect_environment(tmp_path / "cml.toml")
    assert snapshot["beta"] is True
    assert "version" in snapshot
    assert snapshot["sandbox"]["rules"]
    assert "beta" in snapshot["experiments"]
    assert str(tmp_path / "cml.toml") == snapshot["config_file"]
    assert "token" not in json.dumps(snapshot).lower()


def test_beta_command_is_gated(env: dict[str, str], config_path: Path) -> None:
    denied = run_cml(config_path, env, "beta", "inspect")
    assert denied.returncode == 3
    assert "CML-E010" in denied.stderr
    config_path.write_text("[experiments]\nbeta = true\n", encoding="utf-8")
    result = run_cml(config_path, env, "--json", "beta", "inspect")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["command"] == "beta"
    assert payload["data"]["beta"] is True
