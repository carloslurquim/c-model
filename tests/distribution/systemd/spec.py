from __future__ import annotations

import os
from argparse import Namespace
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from cmodel.app import RuntimeContext
from cmodel.cli.commands import tasks as task_commands
from cmodel.paths import resolve_paths
from tests.support import task_config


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
    settings = replace(task_config(), experiments=replace(task_config().experiments, jobs=True))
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
    settings = replace(task_config(), experiments=replace(task_config().experiments, jobs=True))
    context = RuntimeContext(settings, resolve_paths(os.environ))
    for action in ("generate", "install", "enable", "start", "uninstall"):
        assert task_commands.run(Namespace(command="service", action=action), context) == 0
    unit = tmp_path / ".config" / "systemd" / "user" / "cmodel.service"
    assert not unit.exists()
    assert calls.count(["systemctl", "--user", "daemon-reload"]) == 2
    assert ["systemctl", "--user", "enable", "cmodel.service"] in calls
    assert ["systemctl", "--user", "start", "cmodel.service"] in calls
