from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import psutil
import pytest

from cmodel.cli.commands.status import run as status_run
from cmodel.util.telemetry import format_status, system_metrics
from cmodel.version import release_version
from tests.support import (
    BUNDLE,
    ROOT,
    bare_env,
    cml_env,
    doctor_lines,
    run_cml,
)

pytestmark = pytest.mark.bundle


def test_minimal_bundle_commands(tmp_path: Path) -> None:
    if not BUNDLE.exists():
        raise AssertionError("built bundle is missing; run scripts/build.sh before this test")
    commands: tuple[tuple[list[str], str], ...] = (
        (["--version"], f"cml {release_version()} (C-Model)"),
        (["--help"], "usage: cml"),
        (["status"], "cpu: "),
        (["doctor"], "cml doctor"),
        (["config", "path"], "/cml.toml"),
        (["config", "show"], "[core]"),
    )
    for args, prefix in commands:
        result = subprocess.run(
            [str(BUNDLE), *args],
            cwd=ROOT,
            env=bare_env(tmp_path / "bundle-home"),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, (args, result.stderr)
        assert prefix in result.stdout, (args, result.stdout)


def test_bundle_status_telemetry() -> None:
    if not BUNDLE.exists():
        raise AssertionError("built bundle is missing; run scripts/build.sh before this test")
    result = subprocess.run([str(BUNDLE), "status"], capture_output=True, text=True, check=True)
    lines = result.stdout.strip().splitlines()
    assert len(lines) == 3
    assert re.fullmatch(r"cpu: -?\d+(\.\d+)?%", lines[0])
    assert 0 <= float(lines[0][5:-1]) <= 100
    assert re.fullmatch(r"ram: \d+%", lines[1])
    assert 0 <= int(lines[1][5:-1]) <= 100
    assert re.fullmatch(r"disk: \d+%", lines[2])
    assert "INFO" not in lines


def test_status_reads_psutil_and_formats_percentages(monkeypatch: object, capsys: object) -> None:
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None: 12.34)
    monkeypatch.setattr(psutil, "virtual_memory", lambda: type("Memory", (), {"percent": 58.2})())
    monkeypatch.setattr(psutil, "disk_usage", lambda path: type("Disk", (), {"percent": 44.0})())
    metrics = system_metrics()
    assert metrics == {"cpu": 12.34, "ram": 58, "disk": 44}
    assert format_status(metrics) == "cpu: 12.3%\nram: 58%\ndisk: 44%"
    assert status_run(None) == 0  # type: ignore[arg-type]
    output = capsys.readouterr().out
    lines = output.strip().splitlines()
    assert len(lines) == 3
    assert re.fullmatch(r"cpu: \d+\.\d%", lines[0])
    assert re.fullmatch(r"ram: \d+%", lines[1])
    assert "uptime" not in output
    assert not re.search(r"(cpu|ram): .*s", output)


def test_doctor_reports_model_state(env: dict[str, str], config_path: Path) -> None:
    from cmodel._llm.stub.server import StubOllamaServer

    server = StubOllamaServer()
    server.start_thread()
    try:
        result = run_cml(config_path, cml_env(env, server), "doctor", "--json")
    finally:
        server.stop_thread()
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["data"]["ollama_reachable"] is True
    assert payload["data"]["models_count"] == 1
    assert "landlock_abi" in payload["data"]


def test_doctor_reports_install_help(env: dict[str, str], config_path: Path) -> None:
    down_env = {**env, "CML_OLLAMA_HOST": "http://127.0.0.1:1"}
    result = run_cml(config_path, down_env, "doctor", "--json")
    assert result.returncode == 3
    payload = json.loads(result.stdout)
    assert payload["error"]["code"] == "CML-LLM-001"
    assert "install" in payload["data"]["instructions"].lower()
    text = run_cml(config_path, down_env, "doctor")
    assert text.returncode == 0
    assert "install" in text.stdout.lower()


def test_doctor_reports_effective_landlock_enforcement(
    monkeypatch: object, config_path: Path
) -> None:
    import cmodel.cli.commands.doctor as doctor

    monkeypatch.setattr(
        doctor, "probe_rules", lambda: {"abi": 10, "status": "active", "reason": "ok"}
    )
    active = doctor_lines(monkeypatch, config_path)
    assert "landlock_rules:" in active
    assert "active" in active.split("landlock_rules:")[1].splitlines()[0]
    assert "sandbox:" in active
    assert "interpreter capabilities + rlimits + Landlock rules" in active

    monkeypatch.setattr(
        doctor, "probe_rules", lambda: {"abi": 10, "status": "degraded", "reason": "EINVAL"}
    )
    degraded = doctor_lines(monkeypatch, config_path)
    assert "landlock_rules:" in degraded
    assert "degraded (EINVAL)" in degraded
    assert "interpreter capabilities + rlimits (kernel enforcement degraded)" in degraded
