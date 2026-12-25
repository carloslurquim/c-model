"""Doctor command tests."""

from __future__ import annotations

import json
from pathlib import Path

from cml.llm.stub.server import StubOllamaServer

from .conftest import cml_env, run_cml


def test_doctor_up(stub_server: object, env: dict[str, str], config_path: Path) -> None:
    create = stub_server
    server: StubOllamaServer = create()
    result = run_cml(config_path, cml_env(env, server), "doctor", "--json")
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["data"]["ollama_reachable"] is True
    assert payload["data"]["models_count"] == 1
    assert payload["data"]["default_model_present"] is True
    assert "landlock_abi" in payload["data"]


def test_doctor_down_json(env: dict[str, str], config_path: Path) -> None:
    down_env = {**env, "CML_OLLAMA_HOST": "http://127.0.0.1:1"}
    result = run_cml(config_path, down_env, "doctor", "--json")
    assert result.returncode == 3
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "CML-LLM-001"
    assert "install" in payload["data"]["instructions"].lower()


def test_doctor_down_text_has_instructions(env: dict[str, str], config_path: Path) -> None:
    down_env = {**env, "CML_OLLAMA_HOST": "http://127.0.0.1:1"}
    result = run_cml(config_path, down_env, "doctor")
    assert result.returncode == 3
    assert "install" in result.stderr.lower()
