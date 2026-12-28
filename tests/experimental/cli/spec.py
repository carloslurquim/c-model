"""CLI behavior grouped by domain."""

from __future__ import annotations
import asyncio
import contextlib
import json
import re
import subprocess
import sys
from pathlib import Path
import psutil
from tests.support import run_cml, run_cli
from cmodel import __version__
from cmodel.api.auth import authorized, ensure_token
from cmodel.cli import style
from cmodel.cli.commands.status import run as status_run
from cmodel.util.telemetry import format_status, system_metrics
from cmodel.version import release_version
from tests.support import run_cml
def test_experiments_toggle_and_default(env: dict[str, str], config_path: Path) -> None:
    listed = run_cml(config_path, env, "experiments", "list")
    assert "agent_loop" in listed.stdout
    assert "off" in listed.stdout
    enabled = run_cml(config_path, env, "experiments", "enable", "agent_loop")
    assert enabled.returncode == 0, enabled.stderr
    assert "agent_loop = true" in config_path.read_text(encoding="utf-8")


def test_humanize_bytes_and_experiments_alignment(env: dict[str, str], config_path: Path) -> None:
    assert style.humanize_bytes(1_359_293_444) == "1.4 GB"
    assert style.humanize_bytes(397_821_319) == "397.8 MB"
    assert style.humanize_bytes(1_000_000_000_000) == "1.0 TB"
    lines = run_cml(config_path, env, "experiments", "list").stdout.splitlines()
    expected = [lines[0].index(column) for column in ("RISK", "STATE", "DESCRIPTION")]
    for line, risk, state, description in (
        (lines[1], "medium", "off", "bounded"),
        (lines[4], "high", "off", "experimental browser"),
        (lines[5], "medium", "off", "experimental jobs"),
    ):
        assert [line.index(risk), line.index(state), line.index(description)] == expected


def test_browser_status_is_available(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "browser", "status")
    assert result.returncode == 3
    assert "CML-E010" in result.stderr

    config_path.write_text("[experiments]\nbrowser = true\n", encoding="utf-8")
    enabled = run_cml(config_path, env, "browser", "status")
    assert enabled.returncode == 0
    assert "browser:" in enabled.stdout


def test_serve_requires_experiment(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "serve")
    assert result.returncode == 3
    assert "CML-E010" in result.stderr


def test_service_is_hidden_and_gated(env: dict[str, str], config_path: Path) -> None:
    help_result = run_cml(config_path, env, "--help")
    assert "service" in help_result.stdout
    assert "(experimental, gated)" in help_result.stdout
    assert "bench" not in help_result.stdout
    result = run_cml(config_path, env, "service", "install")
    assert result.returncode == 3
    assert "CML-E010" in result.stderr
    bench = run_cml(config_path, env, "bench")
    assert bench.returncode == 1
    assert "invalid choice" in bench.stderr


def test_install_command_is_removed(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "install")
    assert result.returncode == 1
    assert "invalid choice" in result.stderr


def test_help_marks_experimental_commands() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    for line in result.stdout.splitlines():
        if line.strip().startswith(("browser ", "serve ")):
            assert "(experimental)" in line


def test_gated_commands_use_cml_e010(env: dict[str, str], config_path: Path) -> None:
    for command in ("browser", "serve"):
        result = run_cml(config_path, env, command)
        assert result.returncode == 3
        assert "error[CML-E010]:" in result.stderr
        assert "INFO" not in result.stdout
