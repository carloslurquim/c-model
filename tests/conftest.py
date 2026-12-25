"""Shared M1 test fixtures using a stdlib Ollama stub."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from cml.llm.stub.server import StubConfig, StubOllamaServer

ROOT = Path(__file__).resolve().parent.parent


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
def config_path(tmp_path: Path, env: dict[str, str]) -> Path:
    """Return an isolated config path."""
    return tmp_path / "config" / "cml" / "cml.toml"


@pytest.fixture
def stub_server() -> Iterator[Callable[[StubConfig | None], StubOllamaServer]]:
    """Start stub servers on demand and stop them after each test."""
    servers: list[StubOllamaServer] = []

    def create(config: StubConfig | None = None) -> StubOllamaServer:
        server = StubOllamaServer(config)
        server.start_thread()
        servers.append(server)
        return server

    yield create
    for server in servers:
        server.stop_thread()


def cml_env(env: dict[str, str], server: StubOllamaServer) -> dict[str, str]:
    """Point a cml process at the running stub."""
    return {**env, "CML_OLLAMA_HOST": server.host}


def run_cml(
    config: Path,
    env: dict[str, str],
    *args: str,
    input_text: str | None = None,
    timeout: float = 15,
) -> subprocess.CompletedProcess[str]:
    """Run cml from the source tree with an isolated config."""
    return subprocess.run(
        [sys.executable, "-m", "cml", "--config", str(config), *args],
        cwd=ROOT,
        env=env,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
