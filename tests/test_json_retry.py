"""Structured-output retry tests."""

from __future__ import annotations

import json
from pathlib import Path

from cml.llm.stub.server import StubConfig, StubOllamaServer

from .conftest import cml_env, run_cml


def schema_file(tmp_path: Path) -> Path:
    """Write a small JSON schema."""
    path = tmp_path / "schema.json"
    path.write_text(
        json.dumps(
            {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
        ),
        encoding="utf-8",
    )
    return path


def test_invalid_once_then_valid(
    stub_server: object, env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(bad_json=True))
    result = run_cml(
        config_path,
        cml_env(env, server),
        "ask",
        "hi",
        "--json-schema",
        str(schema_file(tmp_path)),
        "--quiet",
    )
    assert result.returncode == 0
    assert json.loads(result.stdout.strip()) == {"ok": True}
    assert server.chat_calls == 2


def test_invalid_twice_raises_typed_error(
    stub_server: object, env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(bad_json=True, valid_json_after=10))
    result = run_cml(
        config_path,
        cml_env(env, server),
        "ask",
        "hi",
        "--json-schema",
        str(schema_file(tmp_path)),
        "--quiet",
    )
    assert result.returncode == 4
    assert "CML-LLM-004" in result.stderr
    assert server.chat_calls == 2
