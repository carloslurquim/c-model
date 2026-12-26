"""CLI parser, command surface, minimal commands, and exit codes."""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import subprocess
import sys
from pathlib import Path

import psutil  # type: ignore[import-untyped]

from cml import __version__
from cml.api.auth import authorized, ensure_token
from cml.cli.commands.status import run as status_run
from cml.util.telemetry import format_status, system_metrics

from .conftest import run_cml

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "dist" / "cml" / "cml"
HEAVY = ("ollama", "rich", "textual", "psutil", "websockets", "sqlite3")


def run_cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run cml from the source tree."""
    return subprocess.run(
        [sys.executable, "-m", "cml", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def bare_env(home: Path) -> dict[str, str]:
    """Return the documented scrubbed environment."""
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C"}


def doctor_context(config_path: Path) -> object:
    """Build a minimal context for doctor output checks."""
    import argparse
    from types import SimpleNamespace

    context = SimpleNamespace(
        config=SimpleNamespace(
            ollama=SimpleNamespace(host="http://127.0.0.1:1"),
            core=SimpleNamespace(model="qwen3:1.7b"),
        ),
        paths=SimpleNamespace(config_file=config_path, state_db=config_path),
        args=argparse.Namespace(json=False, perf=False),
    )
    return context


def doctor_lines(monkeypatch: object, config_path: Path) -> str:
    """Capture doctor text output for one probe result."""
    import cml.cli.commands.doctor as doctor

    monkeypatch.setattr(doctor, "_fetch_json", lambda url, timeout=2.0: None)
    monkeypatch.setattr(doctor, "landlock_abi", lambda: 10)
    captured: list[str] = []
    monkeypatch.setattr("builtins.print", lambda value="": captured.append(str(value)))
    context = doctor_context(config_path)
    with contextlib.suppress(Exception):
        doctor.run(context.args, context)
    return "\n".join(captured)


def test_version_and_ascii_fallback() -> None:
    result = run_cli("--version")
    assert result.returncode == 0
    assert f"cml {__version__} (C-Model)" in result.stdout
    assert "Carlos Lurqui" in result.stdout
    assert result.stdout.count("\u2014") == 2
    ascii_env = {"PATH": "", "CML_ASCII": "1", "PYTHONPATH": str(ROOT / "src")}
    ascii_result = run_cli("--version", env=ascii_env)
    assert ascii_result.returncode == 0
    assert "\u2014" not in ascii_result.stdout


def test_help_matches_argparse() -> None:
    import cml.cli.parser as parser_module

    result = run_cli("--help")
    assert result.returncode == 0
    assert "doctor" in result.stdout
    assert "experiments" in result.stdout
    parser_help = parser_module.build_parser().format_help()
    parser_commands = [
        line.strip().split()[0]
        for line in parser_help.splitlines()
        if line.startswith("    ") and line.strip() and not line.startswith("      ")
    ]
    static_commands = [
        line.strip().split()[0]
        for line in result.stdout.split("commands:")[1].strip().splitlines()
    ]
    assert static_commands == parser_commands
    for option in (
        "--version",
        "--config PATH",
        "--json",
        "--no-color",
        "--plain",
        "--quiet",
        "--verbose",
        "--debug",
    ):
        assert option in result.stdout and option in parser_help


def test_usage_without_tty_keeps_fast_imports() -> None:
    result = run_cli()
    assert result.returncode == 0
    assert "cml --help" in result.stdout
    code = (
        "import cml.cli.parser, sys; "
        "print([name for name in "
        "('rich', 'textual', 'ollama', 'psutil', 'sqlite3') if name in sys.modules])"
    )
    imports = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "", "PYTHONPATH": str(ROOT / "src")},
    )
    assert imports.stdout.strip() == "[]"


def test_minimal_source_commands(tmp_path: Path) -> None:
    commands: tuple[tuple[list[str], str], ...] = (
        (["--version"], f"cml {__version__} (C-Model)"),
        (["--help"], "usage: cml"),
        (["status"], "cpu: "),
        (["doctor"], "cml doctor"),
        (["config", "path"], "/cml.toml"),
        (["config", "show"], "[core]"),
    )
    for args, prefix in commands:
        result = run_cli(*args, env=bare_env(tmp_path / "source-home"))
        assert result.returncode == 0, (args, result.stderr)
        assert prefix in result.stdout, (args, result.stdout)


def test_minimal_bundle_commands(tmp_path: Path) -> None:
    if not BUNDLE.exists():
        raise AssertionError("built bundle is missing; run scripts/build.sh before this test")
    commands: tuple[tuple[list[str], str], ...] = (
        (["--version"], f"cml {__version__} (C-Model)"),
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


def test_minimal_commands_have_no_heavy_imports() -> None:
    code = (
        "import sys\n"
        "from cml.cli.parser import build_parser\n"
        "build_parser().parse_args(['config', 'show'])\n"
        "print([name for name in "
        "('ollama','rich','textual','psutil','websockets','sqlite3') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env={**bare_env(ROOT), "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "[]"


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
    from cml.llm.stub.server import StubOllamaServer

    from .conftest import cml_env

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
    import cml.cli.commands.doctor as doctor

    monkeypatch.setattr(
        doctor, "probe_rules", lambda: {"abi": 10, "status": "active", "reason": "ok"}
    )
    active = doctor_lines(monkeypatch, config_path)
    assert "landlock_rules: active" in active
    assert "sandbox: interpreter capabilities + rlimits + Landlock rules" in active

    monkeypatch.setattr(
        doctor, "probe_rules", lambda: {"abi": 10, "status": "degraded", "reason": "EINVAL"}
    )
    degraded = doctor_lines(monkeypatch, config_path)
    assert "landlock_rules: degraded (EINVAL)" in degraded
    assert "sandbox: interpreter capabilities + rlimits (kernel enforcement degraded)" in degraded


def test_api_requires_token_and_streams_sse(tmp_path: Path) -> None:
    from cml.api.server import ApiServer

    server = ApiServer(tmp_path / "api.token", port=0)

    async def scenario() -> None:
        status, _, _ = await server.route("GET", "/v1/health", {}, b"")
        assert status == 401
        headers = {"authorization": f"Bearer {server.token}"}
        status, content_type, body = await server.route("GET", "/v1/health", headers, b"")
        assert status == 200
        assert body["ok"]
        status, content_type, stream = await server.route(
            "POST", "/v1/ask", headers, b'{"prompt":"hi","stream":true}'
        )
        assert status == 200
        assert content_type == "text/event-stream"
        assert "data:" in stream.decode("utf-8")

    asyncio.run(scenario())


def test_api_token_file_permissions_and_auth(tmp_path: Path) -> None:
    token = ensure_token(tmp_path / "api.token")
    assert token
    assert (tmp_path / "api.token").stat().st_mode & 0o077 == 0
    assert ensure_token(tmp_path / "api.token") == token
    assert authorized("Bearer secret", "secret")
    assert not authorized("Bearer wrong", "secret")
    assert not authorized(None, "secret")


def test_experiments_toggle_and_default(env: dict[str, str], config_path: Path) -> None:
    listed = run_cml(config_path, env, "experiments", "list")
    assert "agent_loop" in listed.stdout
    assert "\toff\t" in listed.stdout
    enabled = run_cml(config_path, env, "experiments", "enable", "agent_loop")
    assert enabled.returncode == 0, enabled.stderr
    assert "agent_loop = true" in config_path.read_text(encoding="utf-8")


def test_browser_status_is_available(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "browser", "status")
    assert result.returncode == 3
    assert "experimental" in result.stderr

    config_path.write_text("[experiments]\nbrowser = true\n", encoding="utf-8")
    enabled = run_cml(config_path, env, "browser", "status")
    assert enabled.returncode == 0
    assert "browser:" in enabled.stdout


def test_serve_requires_experiment(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "serve")
    assert result.returncode == 3
    assert "experimental" in result.stderr


def test_install_command_is_removed(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "install")
    assert result.returncode == 1
    assert "invalid choice" in result.stderr


def test_plain_and_non_tty_output_paths() -> None:
    plain = run_cli("--plain", "doctor")
    assert plain.returncode == 0
    assert "cml doctor" in plain.stdout
    no_tty = run_cli()
    assert no_tty.returncode == 0
    assert "cml --help" in no_tty.stdout


def test_no_args_prints_welcome_without_tui() -> None:
    result = run_cli()
    assert result.returncode == 0
    assert "cml " in result.stdout
    assert "Carlos Lurqui" in result.stdout
    assert "status: cpu " in result.stdout
    for command in (
        "cml --version",
        "cml --help",
        "cml status",
        "cml doctor",
        "cml config path",
        "cml config show",
    ):
        assert command in result.stdout
    assert "try: cml ask ... or cml --help" in result.stdout
    assert "cml: use 'cml --help'" not in result.stdout
    assert "\x1b[" not in result.stdout
