"""Configuration loading tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from cml.config import load_config, resolve_config_paths
from cml.errors import ConfigError


def config_path(tmp_path: Path) -> Path:
    """Return an isolated config file path."""
    return tmp_path / "config" / "cml" / "cml.toml"


def test_defaults_are_written(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    config = load_config(path, {"HOME": str(tmp_path)})
    assert path.exists()
    assert config.core.model == "qwen3:1.7b"
    assert config.limits.max_steps == 2_000_000
    assert config.experiments.agent_loop is False


def test_toml_and_environment_precedence(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('[core]\nmodel = "from-toml"\nnum_predict = 10\n', encoding="utf-8")
    config = load_config(path, {"HOME": str(tmp_path), "CML_CORE_MODEL": "from-env"})
    assert config.core.model == "from-env"
    assert config.core.num_predict == 10
    assert config.core.think is False


def test_resolved_paths_apply_config(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('[paths]\nscripts = "' + str(tmp_path / "work") + '"\n', encoding="utf-8")
    config = load_config(path, {"HOME": str(tmp_path)})
    paths = resolve_config_paths(config, {"HOME": str(tmp_path)})
    assert paths.scripts_dir == tmp_path / "work"


def test_unknown_key_has_suggestion(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('[core]\nmodle = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        load_config(path, {"HOME": str(tmp_path)})
    assert raised.value.code == "CML-CFG-001"
    assert "model" in str(raised.value.note)


def test_out_of_range_value(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("[core]\ntemperature = 5.0\n", encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        load_config(path, {"HOME": str(tmp_path)})
    assert raised.value.code == "CML-CFG-003"


def test_invalid_environment_boolean(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        load_config(
            config_path(tmp_path),
            {"HOME": str(tmp_path), "CML_CORE_THINK": "maybe"},
        )
    assert raised.value.code == "CML-CFG-002"
