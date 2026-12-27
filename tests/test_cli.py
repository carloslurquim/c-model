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

from cmodel import __version__
from cmodel.api.auth import authorized, ensure_token
from cmodel.cli import style
from cmodel.cli.commands.status import run as status_run
from cmodel.util.telemetry import format_status, system_metrics
from cmodel.version import release_version

from .conftest import run_cml

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "dist" / "cml" / "cml"
HEAVY = ("ollama", "rich", "textual", "psutil", "websockets", "sqlite3")


def run_cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run cml from the source tree."""
    return subprocess.run(
        [sys.executable, "-m", "cmodel", *args],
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
    from io import StringIO

    from rich.console import Console

    import cmodel.cli.commands.doctor as doctor
    from cmodel.cli import style

    monkeypatch.setattr(doctor, "_fetch_json", lambda url, timeout=2.0: None)
    monkeypatch.setattr(doctor, "landlock_abi", lambda: 10)
    buffer = StringIO()
    monkeypatch.setattr(
        style, "console", lambda **kwargs: Console(file=buffer, force_terminal=False, no_color=True)
    )
    context = doctor_context(config_path)
    with contextlib.suppress(Exception):
        doctor.run(context.args, context)
    return buffer.getvalue()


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
    import cmodel.cli.parser as parser_module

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
        line.strip().split()[0] for line in result.stdout.split("commands:")[1].strip().splitlines()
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


def test_json_contract_is_consistent(tmp_path: Path) -> None:
    env = bare_env(tmp_path / "json-home")
    for argv in (("--json", "status"), ("status", "--json")):
        result = run_cli(*argv, env=env)
        assert result.returncode == 0, result.stderr
        payload = json.loads(result.stdout)
        assert payload["ok"] is True
        assert payload["command"] == "status"
        assert set(payload["data"]) == {"cpu", "ram", "disk"}
    version = run_cli("--json", "version", env=env)
    assert version.returncode == 0
    assert "\u2588" not in version.stdout
    assert json.loads(version.stdout)["command"] == "version"
    unknown = run_cli("tasks", "show", "missing", "--json", env=env)
    assert unknown.returncode == 4
    assert json.loads(unknown.stdout)["error"]["code"] == "CM-E501"


def test_sandbox_help_lists_command_options() -> None:
    result = run_cli("sandbox", "--help")
    assert result.returncode == 0
    assert "--timeout" in result.stdout
    assert "--env" in result.stdout


def test_usage_without_tty_keeps_fast_imports() -> None:
    result = run_cli()
    assert result.returncode == 0
    assert "cml --help" in result.stdout
    code = (
        "import cmodel.cli.parser, sys; "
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


def test_minimal_commands_have_no_heavy_imports() -> None:
    code = (
        "import sys\n"
        "from cmodel.cli.parser import build_parser\n"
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
    from cmodel._llm.stub.server import StubOllamaServer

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
    import cmodel.cli.commands.doctor as doctor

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
    from cmodel.api.server import ApiServer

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


def test_api_token_rejects_symlink(tmp_path: Path) -> None:
    import pytest
    target = tmp_path / "target"
    target.write_text("secret", encoding="utf-8")
    link = tmp_path / "token"
    link.symlink_to(target)
    with pytest.raises(ValueError):
        ensure_token(link)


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


def test_style_helpers_and_streams(monkeypatch: object, capsys: object) -> None:
    from cmodel.cli import style

    monkeypatch.setenv("NO_COLOR", "1")
    assert style.console().no_color is True
    assert str(style.ok("done")) == "done"
    style.print_ok("done")
    style.print_error("CML-E010", "gated")
    captured = capsys.readouterr()
    assert captured.out == "[OK] done\n"
    assert "error[CML-E010]: gated" in captured.err
    assert "\x1b[" not in captured.out + captured.err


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


def test_debug_environment_adds_traceback(env: dict[str, str], config_path: Path) -> None:
    debug_env = {**env, "CML_DEBUG": "1"}
    result = run_cml(config_path, debug_env, "browser")
    assert result.returncode == 3
    assert "Traceback (most recent call last)" in result.stderr


def test_scrubbed_no_color_has_no_ansi(tmp_path: Path) -> None:
    env = bare_env(tmp_path / "no-color-home")
    env["NO_COLOR"] = "1"
    commands: tuple[tuple[str, ...], ...] = (
        ("status",),
        ("doctor",),
        ("config", "path"),
        ("config", "show"),
        ("browser",),
        ("serve",),
    )
    for command in commands:
        result = run_cli(*command, env=env)
        assert "\x1b[" not in result.stdout + result.stderr


def test_configuration_errors_do_not_use_cm_e702(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    cases = (("experiments", "enable", "bogus"),)
    for command in cases:
        result = run_cml(config_path, env, *command)
        assert result.returncode == 1
        assert "CML-CFG-" in result.stderr
        assert "CM-E702" not in result.stderr

    config_path.write_text(
        '[experiments]\napi = true\n[api]\nenabled = true\nhost = "0.0.0.0"\n',
        encoding="utf-8",
    )
    gated_config = run_cml(config_path, env, "serve")
    assert gated_config.returncode == 1
    assert "CML-CFG-003" in gated_config.stderr
