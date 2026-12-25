"""Fast CLI path tests."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_cml(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the CLI from the source tree."""
    return subprocess.run(
        [sys.executable, "-m", "cml", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_version_output() -> None:
    result = run_cml("--version")
    assert result.returncode == 0
    assert "cml 0.1.0 (C-Model)" in result.stdout
    assert "Carlos Lurqui" in result.stdout


def test_version_ascii_fallback() -> None:
    result = run_cml("--version")
    assert result.returncode == 0
    result_ascii = subprocess.run(
        [sys.executable, "-m", "cml", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "", "CML_ASCII": "1", "PYTHONPATH": str(ROOT / "src")},
    )
    assert result_ascii.returncode == 0
    assert "\u2014" not in result_ascii.stdout
    assert result.stdout.count("\u2014") == 2


def test_help_output() -> None:
    result = run_cml("--help")
    assert result.returncode == 0
    assert "doctor" in result.stdout
    assert "experiments" in result.stdout


def test_parser_has_no_heavy_imports() -> None:
    code = (
        "import cml.cli.parser, sys; "
        "print([name for name in ('rich', 'textual', 'ollama', 'psutil', 'sqlite3') "
        "if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "", "PYTHONPATH": str(ROOT / "src")},
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "[]"


def test_help_has_no_heavy_imports() -> None:
    code = (
        "import contextlib, io, sys\n"
        "from cml.cli.parser import main\n"
        "with contextlib.redirect_stdout(io.StringIO()):\n"
        "    try:\n"
        "        main(['--help'])\n"
        "    except SystemExit:\n"
        "        pass\n"
        "print([name for name in ('cml.config', 'cml.app', 'cml.logging', 'rich', "
        "'textual', 'ollama', 'psutil', 'sqlite3') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "", "PYTHONPATH": str(ROOT / "src")},
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "[]"


def test_version_has_no_ollama_or_rich() -> None:
    code = (
        "import sys\n"
        "from cml.__main__ import main\n"
        "main(['--version'])\n"
        "print([name for name in ('ollama', 'rich', 'httpx') if name in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "", "PYTHONPATH": str(ROOT / "src")},
    )
    assert result.returncode == 0
    assert result.stdout.strip().endswith("[]")


def test_usage_without_tty() -> None:
    result = run_cml()
    assert result.returncode == 0
    assert "cml --help" in result.stdout
