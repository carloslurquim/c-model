    """CLI behavior grouped by domain."""

from __future__ import annotations

import json
import os
import pty
import subprocess
import sys
from pathlib import Path

import pytest

from cmodel import __version__
from cmodel.cli import style
from tests.support import ROOT, bare_env, run_cli, run_cml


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
    assert "beta" in result.stdout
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


@pytest.mark.parametrize("flag_position", ("before", "after"))
def test_config_json_output_is_machine_readable(tmp_path: Path, flag_position: str) -> None:
    env = bare_env(tmp_path / f"config-json-{flag_position}")
    flag = "--json"
    path_argv = (flag, "config", "path") if flag_position == "before" else ("config", "path", flag)
    path = run_cli(*path_argv, env=env)
    assert path.returncode == 0, path.stderr
    assert path.stderr == ""
    path_payload = json.loads(path.stdout)
    assert path_payload["ok"] is True
    assert path_payload["command"] == "config"
    assert set(path_payload["data"]) == {"path"}

    show_argv = (flag, "config", "show") if flag_position == "before" else ("config", "show", flag)
    show = run_cli(*show_argv, env=env)
    assert show.returncode == 0, show.stderr
    assert show.stderr == ""
    show_payload = json.loads(show.stdout)
    assert show_payload["ok"] is True
    assert show_payload["command"] == "config"
    assert "[core]" in show_payload["data"]["toml"]
    assert "\x1b[" not in show.stdout


def test_config_edit_json_is_unsupported(tmp_path: Path) -> None:
    env = bare_env(tmp_path / "config-edit-json")
    result = run_cli("config", "edit", "--json", env=env)
    assert result.returncode == 1
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["command"] == "config"
    assert payload["error"]["code"] == "CML-CFG-005"
    assert "\x1b[" not in result.stdout


def test_config_edit_json_is_unsupported_with_tty(tmp_path: Path) -> None:
    master, slave = pty.openpty()
    try:
        result = subprocess.run(
            [sys.executable, "-m", "cmodel", "config", "edit", "--json"],
            cwd=ROOT,
            env={**bare_env(tmp_path / "config-edit-tty"), "EDITOR": "true"},
            stdin=slave,
            stdout=slave,
            stderr=slave,
            check=False,
        )
        output = os.read(master, 65536).decode("utf-8")
    finally:
        os.close(master)
        os.close(slave)
    assert result.returncode == 1
    payload = json.loads(output)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "CML-CFG-005"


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
    assert "C-Model" in result.stdout
    assert "status: cpu " not in result.stdout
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


def test_welcome_is_bare_json_clean_and_metric_free(tmp_path: Path) -> None:
    welcome = run_cli(env=bare_env(tmp_path / "welcome-home"))
    assert welcome.returncode == 0
    assert "status: cpu " not in welcome.stdout
    assert welcome.stderr == ""
    as_json = run_cli("--json", env=bare_env(tmp_path / "welcome-json-home"))
    assert as_json.returncode == 0
    assert as_json.stderr == ""
    payload = json.loads(as_json.stdout)
    assert payload["command"] == "cml"
    assert payload["data"]["version"]


def test_no_color_dumb_plain_and_ascii_have_no_ansi(tmp_path: Path) -> None:
    base = bare_env(tmp_path / "terminal-home")
    for extra in (
        {"NO_COLOR": "1"},
        {"TERM": "dumb"},
        {"CML_ASCII": "1"},
    ):
        result = run_cli("status", env={**base, **extra})
        assert result.returncode == 0
        assert "\x1b[" not in result.stdout + result.stderr
    plain = run_cli("--plain", "doctor", env=base)
    assert plain.returncode == 0
    assert "\x1b[" not in plain.stdout + plain.stderr
    ascii_welcome = run_cli(env={**base, "CML_ASCII": "1"})
    assert "✓" not in ascii_welcome.stdout


def test_style_helpers_and_streams(monkeypatch: object, capsys: object) -> None:

    monkeypatch.setenv("NO_COLOR", "1")
    assert style.console().no_color is True
    assert str(style.ok("done")) == "done"
    style.print_ok("done")
    style.print_error("CML-E010", "gated")
    captured = capsys.readouterr()
    assert captured.out == "\u2713 done\n"
    assert "error[CML-E010]: gated" in captured.err
    assert "\x1b[" not in captured.out + captured.err


def test_warning_goes_to_stderr(capsys: object) -> None:
    style.print_warn("degraded")
    captured = capsys.readouterr()
    assert "degraded" in captured.err
    assert captured.out == ""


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
