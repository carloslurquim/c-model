"""Shared builders and helpers for C-Model tests."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import os
import re
import subprocess
import sys
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cmodel._llm.streaming import StreamChunk

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "dist" / "cml" / "cml"
METRIC_RE = re.compile(
    r"^\[(\d+|n/a) tok \| (\d+\.\d+|n/a) tok/s \| "
    r"ttft (\d+\.\d+|n/a)s \| total (\d+\.\d+|n/a)s\]$"
)
SCRIPT = (
    "from cmodel import cap, store\n\n@cap(store=True)\ndef main():\n"
    '    store.set("last", "1")\n\nmain()\n'
)


def wait_for_path(server: object, path: str, timeout: float = 5) -> None:
    """Wait until the stub observes a request path."""
    paused = threading.Event()
    for _ in range(int(timeout / 0.005)):
        if path in server.request_paths:  # type: ignore[attr-defined]
            break
        paused.wait(0.005)
    assert path in server.request_paths  # type: ignore[attr-defined]


async def chunks(*items: tuple[str, float, dict[str, object]]) -> AsyncIterator[StreamChunk]:
    """Yield chunks with optional delays."""
    for text, delay, meta in items:
        await asyncio.sleep(delay)
        yield StreamChunk(text=text, meta=meta)


def task_config() -> object:
    """Build a minimal config for task tests."""
    from cmodel.config import (
        ApiConfig,
        Config,
        CoreConfig,
        ExperimentsConfig,
        LimitsConfig,
        OllamaConfig,
        PathConfig,
        SandboxConfig,
    )

    return Config(
        core=CoreConfig(),
        ollama=OllamaConfig(),
        paths=PathConfig(),
        limits=LimitsConfig(),
        sandbox=SandboxConfig(),
        api=ApiConfig(),
        experiments=ExperimentsConfig(),
    )


def claim_once(path: Path, run_id: str, start: Any, results: Any) -> None:
    """Claim one run from an independent child process."""
    from cmodel.runtime.store import Store

    store = Store(path)
    start.wait()
    results.put(store.claim_run(run_id, "backup", "hash", 1000, worker_pid=os.getpid()))
    store.close()


def require_active_landlock() -> None:
    """Skip kernel-dependent checks when Landlock rules are not active."""
    from cmodel._sandbox.landlock import probe_rules

    if probe_rules()["status"] != "active":
        pytest.skip("Landlock is not active on this host")


def sandbox_request(
    tmp_path: Path,
    operation: str,
    args: list[object],
    policy: object,
    *,
    limits: object | None = None,
    timeout: float = 5.0,
) -> object:
    """Build a supervisor request for the isolated temporary directory."""
    from cmodel.config import LimitsConfig
    from cmodel.runtime.protocol import ScriptRequest

    return ScriptRequest(
        id="test",
        operation=operation,
        args=args,
        policy=policy,
        limits=limits or LimitsConfig(max_wall_ms=1000, max_steps=1000),
        script_dir=str(tmp_path),
        cwd=str(tmp_path),
        timeout_s=timeout,
        landlock_mode="auto",
    )


def cml_env(env: dict[str, str], server: object) -> dict[str, str]:
    """Point a cml process at the running stub."""
    return {**env, "CML_OLLAMA_HOST": server.host}  # type: ignore[attr-defined]


def run_cml(
    config: Path,
    env: dict[str, str],
    *args: str,
    input_text: str | None = None,
    timeout: float = 15,
) -> subprocess.CompletedProcess[str]:
    """Run cml from the source tree with an isolated config."""
    return subprocess.run(
        [sys.executable, "-m", "cmodel", "--config", str(config), *args],
        cwd=ROOT,
        env=env,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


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
    return SimpleNamespace(
        config=SimpleNamespace(
            ollama=SimpleNamespace(host="http://127.0.0.1:1"),
            core=SimpleNamespace(model="qwen3:1.7b"),
        ),
        paths=SimpleNamespace(config_file=config_path, state_db=config_path),
        args=argparse.Namespace(json=False, perf=False),
    )


def doctor_lines(monkeypatch: object, config_path: Path) -> str:
    """Capture doctor text output for one probe result."""
    from rich.console import Console

    import cmodel.cli.commands.doctor as doctor
    from cmodel.cli import style

    monkeypatch.setattr(doctor, "_fetch_json", lambda url, timeout=2.0: None)
    monkeypatch.setattr(doctor, "landlock_abi", lambda: 10)
    buffer = io.StringIO()
    monkeypatch.setattr(
        style, "console", lambda **kwargs: Console(file=buffer, force_terminal=False, no_color=True)
    )
    context = doctor_context(config_path)
    with contextlib.suppress(Exception):
        doctor.run(context.args, context)
    return buffer.getvalue()


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Return an isolated process environment and install it in-process."""
    values = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "PYTHONPATH": str(ROOT / "src"),
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """Return an isolated config path."""
    return tmp_path / "config" / "cml" / "cml.toml"


@pytest.fixture
def stub_server() -> Iterator[Callable[[object | None], object]]:
    """Start stub servers on demand and stop them after each test."""
    from cmodel._llm.stub.server import StubConfig, StubOllamaServer

    servers: list[StubOllamaServer] = []

    def create(config: StubConfig | None = None) -> StubOllamaServer:
        server = StubOllamaServer(config)
        server.start_thread()
        servers.append(server)
        return server

    yield create
    for server in servers:
        server.stop_thread()
