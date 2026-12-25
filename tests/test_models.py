"""Model registry command tests."""

from __future__ import annotations

from pathlib import Path

from cml.llm.stub.server import StubConfig, StubOllamaServer

from .conftest import cml_env, run_cml


def test_list_show_ps_rm_copy(stub_server: object, env: dict[str, str], config_path: Path) -> None:
    create = stub_server
    server: StubOllamaServer = create()
    registry_env = cml_env(env, server)
    listed = run_cml(config_path, registry_env, "--plain", "models", "list")
    assert listed.returncode == 0
    assert "qwen3:1.7b" in listed.stdout
    shown = run_cml(config_path, registry_env, "--plain", "models", "show", "qwen3:1.7b")
    assert shown.returncode == 0
    assert "THINKING" in shown.stdout and "yes" in shown.stdout
    running = run_cml(config_path, registry_env, "--plain", "ps")
    assert running.returncode == 0
    assert "qwen3:1.7b" in running.stdout
    removed = run_cml(config_path, registry_env, "--plain", "rm", "qwen3:1.7b")
    assert removed.returncode == 0
    copied = run_cml(config_path, registry_env, "--plain", "models", "copy", "a", "b")
    assert copied.returncode == 0


def test_capability_without_thinking(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(capabilities=("completion",)))
    result = run_cml(
        config_path,
        cml_env(env, server),
        "--plain",
        "model",
        "show",
        "qwen3:1.7b",
    )
    assert result.returncode == 0
    assert "no" in result.stdout
